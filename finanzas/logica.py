"""Cálculos puros (sin Streamlit): limpieza de datos, periodos, KPIs y balance de pareja."""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, datetime, timedelta

import pandas as pd

from finanzas import constantes as C

_SHEETS_EPOCH = datetime(1899, 12, 30)


# --- Limpieza -------------------------------------------------------------------------
def _a_fecha(valor) -> pd.Timestamp | None:
    """Acepta 'YYYY-MM-DD', datetime o el número de serie que usa Google Sheets."""
    if valor is None or (isinstance(valor, str) and not valor.strip()):
        return None
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        if pd.isna(valor):
            return None
        return pd.Timestamp(_SHEETS_EPOCH + timedelta(days=float(valor))).normalize()
    fecha = pd.to_datetime(valor, errors="coerce", dayfirst=False)
    return None if pd.isna(fecha) else fecha.normalize()


def a_numero(valor) -> float:
    """Convierte montos que pueden venir como texto ('S/ 1,234.50') a float."""
    if valor is None:
        return 0.0
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        return 0.0 if pd.isna(valor) else float(valor)
    texto = str(valor).replace("S/", "").replace(" ", "").strip()
    if "," in texto and "." not in texto:
        texto = texto.replace(",", ".")  # "12,50"
    texto = texto.replace(",", "")  # "1,234.50"
    try:
        return float(texto)
    except ValueError:
        return 0.0


def limpiar_gastos(registros: list[dict]) -> pd.DataFrame:
    """Construye un DataFrame tipado y consistente a partir de filas crudas."""
    df = pd.DataFrame(registros, columns=C.COLUMNAS)
    if df.empty:
        df = pd.DataFrame({col: pd.Series(dtype="object") for col in C.COLUMNAS})
        df["fecha"] = pd.to_datetime(df["fecha"])
        df["monto"] = df["monto"].astype(float)
        return df
    df["id"] = df["id"].astype(str).str.strip()
    df = df[df["id"].ne("") & df["id"].ne("None") & df["id"].ne("nan")]
    df["fecha"] = pd.to_datetime(df["fecha"].map(_a_fecha))
    df["monto"] = df["monto"].map(a_numero).astype(float)
    for col in ["categoria", "pagado_por", "tipo", "detalle", "creado_en"]:
        df[col] = df[col].fillna("").astype(str).str.strip()
    df["categoria"] = df["categoria"].map(C.categoria_vigente)
    df = df[df["fecha"].notna()]
    return df.reset_index(drop=True)


# --- Periodos ---------------------------------------------------------------------------
@dataclass(frozen=True)
class Periodo:
    inicio: date
    fin: date  # inclusivo
    etiqueta: str  # para usar dentro de una oración: "diciembre de 2026", "el año 2026"
    es_anual: bool
    corta: str = ""  # para comparaciones ("frente a noviembre", "frente a 2025")

    def dias_transcurridos(self, referencia: date) -> int:
        """Días del periodo que ya pasaron (para promedios y proyecciones justas)."""
        fin = min(self.fin, referencia) if self.inicio <= referencia else self.fin
        return max((fin - self.inicio).days + 1, 1)

    def meses(self, referencia: date) -> int:
        """Meses de ingreso que cubre el periodo (para la tasa de ahorro)."""
        if not self.es_anual:
            return 1
        if self.inicio.year == referencia.year:
            return referencia.month
        return 12


def periodo_mes(anio: int, mes: int) -> Periodo:
    ultimo = calendar.monthrange(anio, mes)[1]
    nombre = C.MESES[mes - 1].lower()
    return Periodo(date(anio, mes, 1), date(anio, mes, ultimo), f"{nombre} de {anio}", False, nombre)


def periodo_anio(anio: int) -> Periodo:
    return Periodo(date(anio, 1, 1), date(anio, 12, 31), f"el año {anio}", True, str(anio))


def periodo_anterior(periodo: Periodo) -> Periodo:
    if periodo.es_anual:
        return periodo_anio(periodo.inicio.year - 1)
    previo = periodo.inicio - timedelta(days=1)
    return periodo_mes(previo.year, previo.month)


def periodo_comparable(periodo: Periodo, referencia: date) -> Periodo:
    """Periodo anterior cortado al mismo número de días (1-11 dic. se compara con 1-11 nov.)."""
    previo = periodo_anterior(periodo)
    if periodo.inicio <= referencia <= periodo.fin:
        fin = min(previo.inicio + timedelta(days=periodo.dias_transcurridos(referencia) - 1), previo.fin)
        return Periodo(previo.inicio, fin, previo.etiqueta, previo.es_anual, previo.corta)
    return previo


def filtrar(df: pd.DataFrame, periodo: Periodo) -> pd.DataFrame:
    if df.empty:
        return df
    mascara = (df["fecha"].dt.date >= periodo.inicio) & (df["fecha"].dt.date <= periodo.fin)
    return df[mascara]


def solo_consumo(df: pd.DataFrame) -> pd.DataFrame:
    """El ahorro/inversión no es gasto: se excluye de rankings y totales de gasto."""
    return df[df["categoria"] != C.CAT_AHORRO]


# --- Diagnóstico ----------------------------------------------------------------------------
def ranking_categorias(df: pd.DataFrame) -> pd.DataFrame:
    """Total por categoría, de mayor a menor, con su porcentaje del total."""
    if df.empty:
        return pd.DataFrame(columns=["categoria", "monto", "pct"])
    rk = df.groupby("categoria", as_index=False)["monto"].sum()
    rk = rk[rk["monto"] > 0].sort_values("monto", ascending=False, ignore_index=True)
    total = rk["monto"].sum()
    rk["pct"] = rk["monto"] / total if total else 0.0
    return rk


def por_tipo(df: pd.DataFrame) -> pd.DataFrame:
    tot = df.groupby("tipo")["monto"].sum().reindex(C.TIPOS, fill_value=0.0)
    return tot.rename_axis("tipo").reset_index()


def serie_diaria(df: pd.DataFrame, periodo: Periodo, referencia: date) -> pd.DataFrame:
    """Gasto por día (o por semana si el periodo es un año), con días sin gasto en 0."""
    fin = min(periodo.fin, referencia) if periodo.inicio <= referencia else periodo.fin
    dias = pd.date_range(periodo.inicio, fin, freq="D")
    diario = df.groupby("fecha")["monto"].sum().reindex(dias, fill_value=0.0)
    serie = diario.rename_axis("fecha").reset_index(name="monto")
    if periodo.es_anual:
        serie["fecha"] = serie["fecha"] - pd.to_timedelta(serie["fecha"].dt.weekday, unit="D")
        serie = serie.groupby("fecha", as_index=False)["monto"].sum()
        serie["fin_de_semana"] = False
    else:
        serie["fin_de_semana"] = serie["fecha"].dt.weekday >= 5
    return serie


@dataclass(frozen=True)
class Fugas:
    hormiga: float
    restaurantes: float
    total: float
    proyeccion_anual: float


def fugas_de_dinero(df: pd.DataFrame, dias: int) -> Fugas:
    """Hormiga + Restaurantes/Delivery (sin contar dos veces) y su proyección a 12 meses."""
    es_hormiga = df["tipo"] == C.TIPO_HORMIGA
    es_resto = df["categoria"] == C.CAT_RESTAURANTES
    total = float(df.loc[es_hormiga | es_resto, "monto"].sum())
    return Fugas(
        hormiga=float(df.loc[es_hormiga, "monto"].sum()),
        restaurantes=float(df.loc[es_resto, "monto"].sum()),
        total=total,
        proyeccion_anual=total / max(dias, 1) * 365,
    )


# --- Balance de pareja ------------------------------------------------------------------------
def proporciones(config: dict) -> tuple[float, float]:
    """Parte que le toca a cada persona de los gastos compartidos."""
    if config.get("modo_reparto") == C.MODO_PROPORCIONAL:
        i1 = max(a_numero(config.get("p1_ingreso")), 0.0)
        i2 = max(a_numero(config.get("p2_ingreso")), 0.0)
        if i1 + i2 > 0:
            return i1 / (i1 + i2), i2 / (i1 + i2)
    return 0.5, 0.5


@dataclass(frozen=True)
class Balance:
    total_compartido: float  # gastos que se reparten entre los dos
    desde_cuenta_comun: float  # parte de lo anterior pagada con la cuenta compartida
    proporcion: dict[str, float]  # parte que le toca a cada uno (0-1)
    pagado: dict[str, float]  # lo que cada persona pagó de su bolsillo
    aporte: dict[str, float]  # bolsillo + su parte de lo pagado con la cuenta compartida
    corresponde: dict[str, float]  # su parte del total compartido
    deudor: str | None  # P1 / P2 / None si están a mano
    acreedor: str | None
    monto: float  # transferencia que deja todo a mano


def _compartidos(df: pd.DataFrame, config: dict) -> pd.DataFrame:
    personales = set(config.get("categorias_personales") or [])
    return df[~df["categoria"].isin(personales) & df["pagado_por"].isin(C.PAGADORES)]


def calcular_balance(df: pd.DataFrame, config: dict, tolerancia: float = 0.5) -> Balance:
    """Compara lo que cada uno aportó a los gastos compartidos con lo que le correspondía.

    * Las categorías marcadas como personales no se reparten.
    * Lo pagado con la cuenta compartida cuenta como aporte de ambos en la proporción
      del reparto (la cuenta se alimenta así), por lo que nunca genera deuda.
    """
    r = dict(zip((C.P1, C.P2), proporciones(config)))
    compartidos = _compartidos(df, config)
    total = float(compartidos["monto"].sum())
    comun = float(compartidos.loc[compartidos["pagado_por"] == C.COMPARTIDA, "monto"].sum())
    pagado = {p: float(compartidos.loc[compartidos["pagado_por"] == p, "monto"].sum()) for p in r}
    aporte = {p: pagado[p] + comun * r[p] for p in r}
    corresponde = {p: total * r[p] for p in r}
    saldo_p1 = aporte[C.P1] - corresponde[C.P1]  # > 0: P1 puso de más
    if abs(saldo_p1) < tolerancia:
        deudor = acreedor = None
    elif saldo_p1 > 0:
        deudor, acreedor = C.P2, C.P1
    else:
        deudor, acreedor = C.P1, C.P2
    return Balance(
        total_compartido=total,
        desde_cuenta_comun=comun,
        proporcion=r,
        pagado=pagado,
        aporte=aporte,
        corresponde=corresponde,
        deudor=deudor,
        acreedor=acreedor,
        monto=round(abs(saldo_p1), 2) if deudor else 0.0,
    )


def aporte_por_categoria(df: pd.DataFrame, config: dict) -> pd.DataFrame:
    """Monto de gastos compartidos por categoría y por quién lo pagó."""
    compartidos = _compartidos(df, config)
    if compartidos.empty:
        return pd.DataFrame(columns=["categoria", "pagado_por", "monto"])
    tabla = compartidos.groupby(["categoria", "pagado_por"], as_index=False)["monto"].sum()
    orden = tabla.groupby("categoria")["monto"].sum().sort_values(ascending=False).index
    tabla["categoria"] = pd.Categorical(tabla["categoria"], categories=list(orden), ordered=True)
    return tabla.sort_values(["categoria", "pagado_por"]).reset_index(drop=True)


def tasa_ahorro(df_periodo: pd.DataFrame, config: dict, meses: int) -> tuple[float, float, float]:
    """(ingresos del periodo, gasto de consumo, tasa de ahorro entre 0 y 1)."""
    ingresos = (a_numero(config.get("p1_ingreso")) + a_numero(config.get("p2_ingreso"))) * meses
    gasto = float(solo_consumo(df_periodo)["monto"].sum())
    tasa = (ingresos - gasto) / ingresos if ingresos > 0 else 0.0
    return ingresos, gasto, tasa


# --- Datos de ejemplo -------------------------------------------------------------------------
_EJEMPLOS = [
    # (día relativo 0-1, monto, categoría, pagó, tipo, detalle)
    (0.00, 245.80, C.CAT_VIVIENDA, C.P1, C.TIPO_FIJO, "Luz del Sur - recibo"),
    (0.02, 258.00, C.CAT_VIVIENDA, C.P2, C.TIPO_FIJO, "Mantenimiento del edificio"),
    (0.05, 800.00, C.CAT_AHORRO, C.COMPARTIDA, C.TIPO_FIJO, "Fondo de emergencia"),
    (0.10, 286.40, C.CAT_SUPER, C.COMPARTIDA, C.TIPO_VARIABLE, "Plaza Vea - compra semanal"),
    (0.15, 119.90, C.CAT_VIVIENDA, C.COMPARTIDA, C.TIPO_FIJO, "Internet Movistar"),
    (0.22, 18.50, C.CAT_TRANSPORTE, C.P1, C.TIPO_VARIABLE, "Uber a Miraflores"),
    (0.30, 52.90, C.CAT_RESTAURANTES, C.P2, C.TIPO_VARIABLE, "Rappi - Domino's"),
    (0.38, 44.90, C.CAT_SUSCRIPCIONES, C.P1, C.TIPO_FIJO, "Netflix"),
    (0.45, 78.00, C.CAT_OCIO, C.P1, C.TIPO_VARIABLE, "Cineplanet + canchita"),
    (0.52, 9.50, C.CAT_SUPER, C.P2, C.TIPO_HORMIGA, "Inca Kola y snacks en Tambo"),
    (0.60, 180.00, C.CAT_MASCOTAS, C.COMPARTIDA, C.TIPO_VARIABLE, "Veterinaria - control y vacunas"),
    (0.68, 63.20, C.CAT_SALUD, C.P2, C.TIPO_VARIABLE, "Inkafarma"),
    (0.78, 154.70, C.CAT_SUPER, C.P1, C.TIPO_VARIABLE, "Tottus"),
    (0.88, 32.60, C.CAT_LIMPIEZA, C.P1, C.TIPO_VARIABLE, "Lejía, cera y sapolio"),
    (1.00, 14.50, C.CAT_RESTAURANTES, C.P2, C.TIPO_HORMIGA, "Café en Starbucks"),
]


def registros_ejemplo(referencia: date) -> list[dict]:
    """15 gastos típicos de Lima repartidos entre el día 1 y hoy del mes actual."""
    dias_disponibles = referencia.day - 1
    filas = []
    for i, (rel, monto, cat, pago, tipo, detalle) in enumerate(_EJEMPLOS, start=1):
        dia = referencia.replace(day=1) + timedelta(days=round(rel * dias_disponibles))
        filas.append(
            {
                "id": f"demo-{i:02d}",
                "fecha": dia.isoformat(),
                "monto": monto,
                "categoria": cat,
                "pagado_por": pago,
                "tipo": tipo,
                "detalle": detalle,
                "creado_en": f"{referencia.isoformat()}T00:00:{i:02d}",
            }
        )
    return filas


# --- Edición de la tabla completa ---------------------------------------------------------------
def _canonica(fila: dict) -> dict:
    fecha = _a_fecha(fila.get("fecha"))
    return {
        "id": str(fila.get("id") or ""),
        "fecha": fecha.date().isoformat() if fecha is not None else "",
        "monto": round(a_numero(fila.get("monto")), 2),
        "categoria": str(fila.get("categoria") or "").strip(),
        "pagado_por": str(fila.get("pagado_por") or "").strip(),
        "tipo": str(fila.get("tipo") or "").strip(),
        "detalle": "" if pd.isna(fila.get("detalle")) else str(fila.get("detalle") or "").strip(),
        "creado_en": str(fila.get("creado_en") or ""),
    }


def _sin_id(valor) -> bool:
    return valor is None or (isinstance(valor, float) and pd.isna(valor)) or str(valor).strip() in {"", "nan", "None"}


def diferencias(original: pd.DataFrame, editado: pd.DataFrame) -> tuple[list[dict], list[dict], list[str]]:
    """Compara la tabla antes/después de editar: (nuevas, modificadas, ids_borrados).

    Ambas tablas usan las claves internas (P1/P2/Compartida) en ``pagado_por``.
    """
    antes = {str(f["id"]): _canonica(f) for f in original.to_dict("records")}
    nuevas, modificadas, vistos = [], [], set()
    for fila in editado.to_dict("records"):
        if _sin_id(fila.get("id")):
            nuevas.append(_canonica(fila))
            continue
        canon = _canonica(fila)
        vistos.add(canon["id"])
        previa = antes.get(canon["id"])
        if previa is not None:
            canon["creado_en"] = previa["creado_en"]
            if canon != previa:
                modificadas.append(canon)
    borrados = [i for i in antes if i not in vistos]
    return nuevas, modificadas, borrados
