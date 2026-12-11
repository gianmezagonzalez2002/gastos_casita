"""Capa de persistencia: Google Sheets en la nube, o SQLite local como respaldo.

Ambos backends exponen la misma interfaz y trabajan con filas planas (dict por gasto).
Las escrituras son por fila (agregar / actualizar / borrar por id), de modo que los dos
celulares pueden registrar gastos a la vez sin pisarse los datos.
"""

from __future__ import annotations

import json
import os
import sqlite3
from abc import ABC, abstractmethod
from contextlib import closing
from pathlib import Path
from typing import Any

from finanzas import constantes as C

HOJA_GASTOS = "gastos"
HOJA_CONFIG = "config"


class Almacenamiento(ABC):
    nombre: str
    es_nube: bool

    @abstractmethod
    def leer_gastos(self) -> list[dict]: ...

    @abstractmethod
    def agregar_gastos(self, filas: list[dict]) -> None: ...

    @abstractmethod
    def actualizar_gastos(self, filas: list[dict]) -> None:
        """Reemplaza las filas cuyo id coincide (las que ya no existen se ignoran)."""

    @abstractmethod
    def eliminar_gastos(self, ids: list[str]) -> None: ...

    @abstractmethod
    def leer_config(self) -> dict[str, Any]: ...

    @abstractmethod
    def guardar_config(self, cambios: dict[str, Any]) -> None: ...


def _fila_ordenada(fila: dict) -> list:
    valores = []
    for col in C.COLUMNAS:
        v = fila.get(col, "")
        if col == "monto":
            v = round(float(v or 0), 2)
        elif v is None:
            v = ""
        else:
            v = str(v)
        valores.append(v)
    return valores


# --- SQLite -------------------------------------------------------------------------------
class AlmacenamientoSQLite(Almacenamiento):
    es_nube = False

    def __init__(self, ruta: str | Path):
        self.ruta = Path(ruta)
        self.nombre = f"Local · {self.ruta.name}"
        with closing(self._conectar()) as con, con:
            con.execute(
                """CREATE TABLE IF NOT EXISTS gastos (
                    id TEXT PRIMARY KEY, fecha TEXT NOT NULL, monto REAL NOT NULL,
                    categoria TEXT, pagado_por TEXT, tipo TEXT, detalle TEXT, creado_en TEXT)"""
            )
            con.execute("CREATE TABLE IF NOT EXISTS config (clave TEXT PRIMARY KEY, valor TEXT)")

    def _conectar(self) -> sqlite3.Connection:
        con = sqlite3.connect(self.ruta, timeout=10)
        con.row_factory = sqlite3.Row
        return con

    def leer_gastos(self) -> list[dict]:
        with closing(self._conectar()) as con:
            filas = con.execute(f"SELECT {', '.join(C.COLUMNAS)} FROM gastos").fetchall()
        return [dict(f) for f in filas]

    def agregar_gastos(self, filas: list[dict]) -> None:
        if not filas:
            return
        marcadores = ", ".join("?" for _ in C.COLUMNAS)
        with closing(self._conectar()) as con, con:
            con.executemany(
                f"INSERT OR REPLACE INTO gastos ({', '.join(C.COLUMNAS)}) VALUES ({marcadores})",
                [_fila_ordenada(f) for f in filas],
            )

    def actualizar_gastos(self, filas: list[dict]) -> None:
        if not filas:
            return
        columnas = [c for c in C.COLUMNAS if c != "id"]
        asignaciones = ", ".join(f"{c} = ?" for c in columnas)
        with closing(self._conectar()) as con, con:
            for fila in filas:
                valores = dict(zip(C.COLUMNAS, _fila_ordenada(fila)))
                con.execute(
                    f"UPDATE gastos SET {asignaciones} WHERE id = ?",
                    [valores[c] for c in columnas] + [valores["id"]],
                )

    def eliminar_gastos(self, ids: list[str]) -> None:
        if not ids:
            return
        with closing(self._conectar()) as con, con:
            con.executemany("DELETE FROM gastos WHERE id = ?", [(i,) for i in ids])

    def leer_config(self) -> dict[str, Any]:
        with closing(self._conectar()) as con:
            filas = con.execute("SELECT clave, valor FROM config").fetchall()
        return {f["clave"]: json.loads(f["valor"]) for f in filas}

    def guardar_config(self, cambios: dict[str, Any]) -> None:
        with closing(self._conectar()) as con, con:
            con.executemany(
                "INSERT OR REPLACE INTO config (clave, valor) VALUES (?, ?)",
                [(k, json.dumps(v, ensure_ascii=False)) for k, v in cambios.items()],
            )


# --- Google Sheets ----------------------------------------------------------------------------
class AlmacenamientoGoogleSheets(Almacenamiento):
    es_nube = True

    def __init__(self, credenciales: dict, hoja: str):
        import gspread  # import diferido: solo hace falta si hay credenciales

        self._gspread = gspread
        cliente = gspread.service_account_from_dict(credenciales)
        self.libro = cliente.open_by_url(hoja) if hoja.startswith("http") else cliente.open_by_key(hoja)
        self.nombre = f"Google Sheets · {self.libro.title}"
        self.ws_gastos = self._hoja(HOJA_GASTOS, C.COLUMNAS)
        self.ws_config = self._hoja(HOJA_CONFIG, ["clave", "valor"])

    def _hoja(self, titulo: str, encabezado: list[str]):
        try:
            ws = self.libro.worksheet(titulo)
        except self._gspread.WorksheetNotFound:
            ws = self.libro.add_worksheet(title=titulo, rows=1000, cols=len(encabezado))
        if ws.row_values(1) != encabezado:
            ws.update([encabezado], "A1", value_input_option="RAW")
            ws.freeze(rows=1)
        return ws

    def leer_gastos(self) -> list[dict]:
        # UNFORMATTED: los montos llegan como número sin importar la configuración
        # regional de la hoja (evita confundir "12,50" con 1250).
        valores = self.ws_gastos.get_all_values(value_render_option="UNFORMATTED_VALUE")
        if len(valores) <= 1:
            return []
        encabezado = valores[0]
        return [dict(zip(encabezado, fila)) for fila in valores[1:] if any(v != "" for v in fila)]

    def _filas_por_id(self) -> dict[str, int]:
        ids = self.ws_gastos.col_values(1)
        return {str(v): i for i, v in enumerate(ids, start=1) if i > 1 and v}

    def agregar_gastos(self, filas: list[dict]) -> None:
        if filas:
            self.ws_gastos.append_rows(
                [_fila_ordenada(f) for f in filas],
                value_input_option="RAW",
                insert_data_option="INSERT_ROWS",
                table_range="A1",
            )

    def actualizar_gastos(self, filas: list[dict]) -> None:
        if not filas:
            return
        posiciones = self._filas_por_id()
        ultima_col = chr(ord("A") + len(C.COLUMNAS) - 1)
        cambios = [
            {"range": f"A{posiciones[f['id']]}:{ultima_col}{posiciones[f['id']]}", "values": [_fila_ordenada(f)]}
            for f in filas
            if f["id"] in posiciones
        ]
        if cambios:
            self.ws_gastos.batch_update(cambios, value_input_option="RAW")

    def eliminar_gastos(self, ids: list[str]) -> None:
        posiciones = self._filas_por_id()
        filas = sorted((posiciones[i] for i in ids if i in posiciones), reverse=True)
        if not filas:
            return
        # De abajo hacia arriba para que los índices no se desplacen; una sola llamada a la API.
        pedidos = [
            {
                "deleteDimension": {
                    "range": {"sheetId": self.ws_gastos.id, "dimension": "ROWS", "startIndex": f - 1, "endIndex": f}
                }
            }
            for f in filas
        ]
        self.libro.batch_update({"requests": pedidos})

    def leer_config(self) -> dict[str, Any]:
        config = {}
        for fila in self.ws_config.get_all_values()[1:]:
            if len(fila) >= 2 and fila[0]:
                try:
                    config[fila[0]] = json.loads(fila[1])
                except json.JSONDecodeError:
                    config[fila[0]] = fila[1]
        return config

    def guardar_config(self, cambios: dict[str, Any]) -> None:
        actual = self.leer_config()
        actual.update(cambios)
        filas = [["clave", "valor"]] + [[k, json.dumps(v, ensure_ascii=False)] for k, v in actual.items()]
        self.ws_config.clear()
        self.ws_config.update(filas, "A1", value_input_option="RAW")


# --- Selección del backend ----------------------------------------------------------------------
def leer_ajustes_gsheets(secrets: dict) -> tuple[dict, str] | None:
    """Extrae (credenciales, url_o_id_de_la_hoja) de st.secrets, si están configurados.

    Acepta dos formatos de secrets.toml:
      A) [gsheets] spreadsheet = "..."   +   [gcp_service_account] ...
      B) [connections.gsheets] spreadsheet = "..." + campos de la cuenta de servicio
         (el formato de st-gsheets-connection).
    """
    if "gcp_service_account" in secrets and "spreadsheet" in secrets.get("gsheets", {}):
        return dict(secrets["gcp_service_account"]), str(secrets["gsheets"]["spreadsheet"])
    conexion = secrets.get("connections", {}).get("gsheets", {})
    if conexion.get("spreadsheet") and conexion.get("private_key"):
        credenciales = {k: v for k, v in conexion.items() if k not in {"spreadsheet", "worksheet"}}
        credenciales.setdefault("type", "service_account")
        return credenciales, str(conexion["spreadsheet"])
    return None


def ruta_local() -> Path:
    return Path(os.environ.get("FINANZAS_DB", Path(__file__).resolve().parent.parent / "gastos.db"))
