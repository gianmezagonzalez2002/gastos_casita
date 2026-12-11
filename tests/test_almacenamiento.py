"""Pruebas de ambos backends. Google Sheets se simula en memoria (sin red ni credenciales)."""

import gspread
import pytest

from finanzas import constantes as C
from finanzas.almacenamiento import (
    AlmacenamientoGoogleSheets,
    AlmacenamientoSQLite,
    leer_ajustes_gsheets,
)


class HojaFalsa:
    def __init__(self, titulo, sheet_id):
        self.title, self.id, self.celdas = titulo, sheet_id, []

    def row_values(self, n):
        return list(self.celdas[n - 1]) if len(self.celdas) >= n else []

    def update(self, valores, rango, value_input_option=None):
        assert rango == "A1"
        for i, fila in enumerate(valores):
            if i < len(self.celdas):
                self.celdas[i] = list(fila)
            else:
                self.celdas.append(list(fila))

    def freeze(self, rows):
        pass

    def clear(self):
        self.celdas = []

    def get_all_values(self, value_render_option=None):
        return [list(f) for f in self.celdas]

    def col_values(self, col):
        return [f[col - 1] for f in self.celdas]

    def append_rows(self, filas, value_input_option=None, insert_data_option=None, table_range=None):
        assert value_input_option == "RAW"
        self.celdas.extend(list(f) for f in filas)

    def batch_update(self, cambios, value_input_option=None):
        for cambio in cambios:
            fila = int(cambio["range"].split(":")[0][1:])
            self.celdas[fila - 1] = list(cambio["values"][0])


class LibroFalso:
    title = "Gastos casita"

    def __init__(self):
        self.hojas = {}

    def worksheet(self, titulo):
        if titulo not in self.hojas:
            raise gspread.WorksheetNotFound(titulo)
        return self.hojas[titulo]

    def add_worksheet(self, title, rows, cols):
        self.hojas[title] = HojaFalsa(title, len(self.hojas) + 1)
        return self.hojas[title]

    def batch_update(self, cuerpo):
        por_id = {h.id: h for h in self.hojas.values()}
        for pedido in cuerpo["requests"]:  # vienen de abajo hacia arriba
            rango = pedido["deleteDimension"]["range"]
            del por_id[rango["sheetId"]].celdas[rango["startIndex"] : rango["endIndex"]]


@pytest.fixture(params=["sqlite", "gsheets"])
def almacen(request, tmp_path, monkeypatch):
    if request.param == "sqlite":
        return AlmacenamientoSQLite(tmp_path / "t.db")
    libro = LibroFalso()

    class ClienteFalso:
        def open_by_url(self, url):
            return libro

        open_by_key = open_by_url

    monkeypatch.setattr(gspread, "service_account_from_dict", lambda cred: ClienteFalso())
    return AlmacenamientoGoogleSheets({"type": "service_account"}, "https://docs.google.com/spreadsheets/d/x")


def _gasto(i, **extra):
    return {"id": f"g{i}", "fecha": "2026-12-0" + str(i), "monto": 10.0 * i, "categoria": C.CAT_SUPER,
            "pagado_por": C.P1, "tipo": C.TIPO_VARIABLE, "detalle": f"d{i}", "creado_en": "t", **extra}


def test_crud(almacen):
    almacen.agregar_gastos([_gasto(1), _gasto(2), _gasto(3), _gasto(4)])
    almacen.actualizar_gastos([_gasto(2, monto=99.5, detalle="editado")])
    almacen.eliminar_gastos(["g1", "g3", "no-existe"])
    filas = {f["id"]: f for f in almacen.leer_gastos()}
    assert set(filas) == {"g2", "g4"}
    assert float(filas["g2"]["monto"]) == 99.5 and filas["g2"]["detalle"] == "editado"


def test_config(almacen):
    assert almacen.leer_config() == {}
    almacen.guardar_config({"p1_nombre": "Ana", "categorias_activas": [C.CAT_SUPER]})
    almacen.guardar_config({"p2_nombre": "Luis"})
    assert almacen.leer_config() == {"p1_nombre": "Ana", "p2_nombre": "Luis", "categorias_activas": [C.CAT_SUPER]}


def test_leer_ajustes_gsheets():
    assert leer_ajustes_gsheets({}) is None
    cred = {"type": "service_account", "private_key": "k", "client_email": "x@y"}
    assert leer_ajustes_gsheets({"gsheets": {"spreadsheet": "URL"}, "gcp_service_account": cred}) == (cred, "URL")
    formato_b = {"connections": {"gsheets": {"spreadsheet": "URL", "worksheet": "0", **cred}}}
    assert leer_ajustes_gsheets(formato_b) == (cred, "URL")
