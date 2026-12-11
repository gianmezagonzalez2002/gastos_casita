from datetime import date

import pandas as pd
import pytest

from finanzas import constantes as C
from finanzas import logica as L
from finanzas.categorias import inferir_categoria, inferir_tipo


def _df(filas):
    base = {"detalle": "", "tipo": C.TIPO_VARIABLE, "creado_en": ""}
    registros = [{**base, "id": f"x{i}", **f} for i, f in enumerate(filas)]
    return L.limpiar_gastos(registros)


# --- Categorías ---------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("detalle", "esperada"),
    [
        ("Plaza Vea", C.CAT_SUPER),
        ("taxi nieve", C.CAT_MASCOTAS),  # del Excel: taxi al veterinario
        ("Análisis Nieve", C.CAT_MASCOTAS),
        ("pollo nieve", C.CAT_MASCOTAS),
        ("Luz del Sur mayo", C.CAT_VIVIENDA),
        ("agua con gas", C.CAT_SUPER),  # no confundir con el gas de la casa
        ("gas", C.CAT_VIVIENDA),
        ("Uber a Miraflores", C.CAT_TRANSPORTE),
        ("Rappi - Domino's", C.CAT_RESTAURANTES),
        ("Cineplanet", C.CAT_OCIO),
        ("Netflix", C.CAT_SUSCRIPCIONES),
        ("Inkafarma", C.CAT_SALUD),
        ("lejía + cera", C.CAT_LIMPIEZA),
        ("papel de regalo", C.CAT_REGALOS),
        ("limpiatodo tottus", C.CAT_LIMPIEZA),
        ("", None),
        ("algo totalmente nuevo", None),
    ],
)
def test_inferir_categoria(detalle, esperada):
    assert inferir_categoria(detalle) == esperada


def test_inferir_tipo():
    assert inferir_tipo(C.CAT_VIVIENDA, "Luz", 240, 15) == C.TIPO_FIJO
    assert inferir_tipo(C.CAT_SUPER, "Inca Kola", 4, 15) == C.TIPO_HORMIGA
    assert inferir_tipo(C.CAT_RESTAURANTES, "menú", 12, 15) == C.TIPO_HORMIGA
    assert inferir_tipo(C.CAT_RESTAURANTES, "cena aniversario", 180, 15) == C.TIPO_VARIABLE
    assert inferir_tipo(C.CAT_SUPER, "pan", 5, 15) == C.TIPO_VARIABLE


# --- Limpieza -----------------------------------------------------------------------------
def test_limpiar_acepta_formatos_de_sheets():
    df = L.limpiar_gastos(
        [
            {"id": "a", "fecha": "2026-12-01", "monto": "1,234.50", "categoria": "x", "pagado_por": "P1"},
            {"id": "b", "fecha": 46000, "monto": 10, "categoria": "x", "pagado_por": "P2"},  # serial de Sheets
            {"id": "", "fecha": "2026-12-01", "monto": 5},  # sin id: se descarta
            {"id": "c", "fecha": "no es fecha", "monto": 5},  # fecha inválida: se descarta
        ]
    )
    assert list(df["id"]) == ["a", "b"]
    assert df["monto"].tolist() == [1234.5, 10.0]
    assert df["fecha"].iloc[1] == pd.Timestamp("2025-12-09")


# --- Periodos -------------------------------------------------------------------------------
def test_periodos():
    dic = L.periodo_mes(2026, 12)
    assert dic.dias_transcurridos(date(2026, 12, 11)) == 11
    assert dic.dias_transcurridos(date(2027, 1, 5)) == 31
    comp = L.periodo_comparable(dic, date(2026, 12, 11))
    assert (comp.inicio, comp.fin) == (date(2026, 11, 1), date(2026, 11, 11))
    # 31 de marzo se compara con todo febrero (28 días), sin pasarse de mes
    assert L.periodo_comparable(L.periodo_mes(2026, 3), date(2026, 3, 31)).fin == date(2026, 2, 28)
    assert L.periodo_anio(2026).meses(date(2026, 12, 11)) == 12
    assert L.periodo_anio(2026).meses(date(2026, 4, 2)) == 4


# --- Balance --------------------------------------------------------------------------------
CFG = {**C.CONFIG_DEFAULT}


def test_balance_50_50():
    df = _df(
        [
            {"fecha": "2026-12-01", "monto": 300, "categoria": C.CAT_SUPER, "pagado_por": C.P1},
            {"fecha": "2026-12-02", "monto": 100, "categoria": C.CAT_OCIO, "pagado_por": C.P2},
            {"fecha": "2026-12-03", "monto": 200, "categoria": C.CAT_VIVIENDA, "pagado_por": C.COMPARTIDA},
            {"fecha": "2026-12-04", "monto": 999, "categoria": C.CAT_PERSONALES, "pagado_por": C.P2},
        ]
    )
    b = L.calcular_balance(df, CFG)
    assert b.total_compartido == 600  # las compras personales no se reparten
    assert (b.deudor, b.acreedor, b.monto) == (C.P2, C.P1, 100.0)
    assert b.aporte[C.P1] == 400 and b.corresponde[C.P1] == 300


def test_balance_proporcional():
    cfg = {**CFG, "modo_reparto": C.MODO_PROPORCIONAL, "p1_ingreso": 6000, "p2_ingreso": 4000}
    df = _df([{"fecha": "2026-12-01", "monto": 1000, "categoria": C.CAT_VIVIENDA, "pagado_por": C.P2}])
    b = L.calcular_balance(df, cfg)
    assert b.proporcion == {C.P1: 0.6, C.P2: 0.4}
    assert (b.deudor, b.acreedor, b.monto) == (C.P1, C.P2, 600.0)


def test_balance_a_mano_y_cuenta_comun():
    df = _df(
        [
            {"fecha": "2026-12-01", "monto": 50, "categoria": C.CAT_SUPER, "pagado_por": C.P1},
            {"fecha": "2026-12-02", "monto": 50.2, "categoria": C.CAT_SUPER, "pagado_por": C.P2},
            {"fecha": "2026-12-03", "monto": 900, "categoria": C.CAT_VIVIENDA, "pagado_por": C.COMPARTIDA},
        ]
    )
    b = L.calcular_balance(df, CFG)
    assert b.deudor is None and b.monto == 0.0


# --- Diagnóstico --------------------------------------------------------------------------------
def test_ranking_y_fugas():
    df = _df(
        [
            {"fecha": "2026-12-01", "monto": 60, "categoria": C.CAT_RESTAURANTES, "pagado_por": C.P1,
             "tipo": C.TIPO_HORMIGA},
            {"fecha": "2026-12-02", "monto": 40, "categoria": C.CAT_SUPER, "pagado_por": C.P2,
             "tipo": C.TIPO_HORMIGA},
            {"fecha": "2026-12-03", "monto": 300, "categoria": C.CAT_SUPER, "pagado_por": C.P2},
        ]
    )
    rk = L.ranking_categorias(df)
    assert rk["categoria"].tolist() == [C.CAT_SUPER, C.CAT_RESTAURANTES]
    assert rk["pct"].round(2).tolist() == [0.85, 0.15]
    f = L.fugas_de_dinero(df, dias=10)
    assert f.total == 100  # el gasto que es hormiga Y restaurante no se cuenta dos veces
    assert f.proyeccion_anual == pytest.approx(3650)


def test_ejemplos_en_mes_actual():
    filas = L.registros_ejemplo(date(2026, 12, 11))
    assert len(filas) == 15
    assert all("2026-12-01" <= f["fecha"] <= "2026-12-11" for f in filas)
    assert len({f["id"] for f in filas}) == 15


# --- Edición de la tabla ----------------------------------------------------------------------------
def test_diferencias_editor():
    original = _df(
        [
            {"fecha": "2026-12-01", "monto": 10, "categoria": C.CAT_SUPER, "pagado_por": C.P1},
            {"fecha": "2026-12-02", "monto": 20, "categoria": C.CAT_SUPER, "pagado_por": C.P2},
            {"fecha": "2026-12-03", "monto": 30, "categoria": C.CAT_SUPER, "pagado_por": C.P2},
        ]
    )
    editado = original.copy()
    editado["fecha"] = editado["fecha"].dt.date  # como lo devuelve st.data_editor
    editado.loc[1, "monto"] = 25.0
    editado = editado.drop(index=2)
    nueva = {"id": None, "fecha": date(2026, 12, 9), "monto": 7.5, "categoria": C.CAT_OCIO,
             "pagado_por": C.P1, "tipo": C.TIPO_HORMIGA, "detalle": None, "creado_en": None}
    editado = pd.concat([editado, pd.DataFrame([nueva])], ignore_index=True)

    nuevas, modificadas, borrados = L.diferencias(original, editado)
    assert [(n["monto"], n["fecha"], n["detalle"]) for n in nuevas] == [(7.5, "2026-12-09", "")]
    assert [(m["id"], m["monto"]) for m in modificadas] == [("x1", 25.0)]
    assert borrados == ["x2"]


# --- Textos y compatibilidad ---------------------------------------------------------------------
def test_etiquetas_de_periodo_en_minuscula():
    assert L.periodo_mes(2026, 12).etiqueta == "diciembre de 2026"
    assert L.periodo_mes(2026, 12).corta == "diciembre"
    assert (L.periodo_anio(2026).etiqueta, L.periodo_anio(2026).corta) == ("el año 2026", "2026")
    assert L.periodo_comparable(L.periodo_mes(2026, 12), date(2026, 12, 11)).corta == "noviembre"


def test_categorias_antiguas_se_traducen():
    df = L.limpiar_gastos(
        [
            {"id": "a", "fecha": "2026-12-01", "monto": 10, "categoria": "🍽️ Restaurantes/Delivery"},
            {"id": "b", "fecha": "2026-12-01", "monto": 5, "categoria": "🚕 Transporte/Apps"},
            {"id": "c", "fecha": "2026-12-01", "monto": 1, "categoria": "👶 Bebé"},  # creada por el usuario
        ]
    )
    assert df["categoria"].tolist() == [C.CAT_RESTAURANTES, C.CAT_TRANSPORTE, "👶 Bebé"]
    assert set(C.RENOMBRES.values()) <= set(C.CATEGORIAS)


def test_porcentaje_con_espacio():
    from finanzas.graficos import porcentaje

    assert porcentaje(0.396) == "40 %"
    assert porcentaje(0.0255, 1) == "2.5 %" or porcentaje(0.0255, 1) == "2.6 %"
