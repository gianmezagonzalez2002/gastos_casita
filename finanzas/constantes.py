"""Constantes compartidas por toda la app."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

# Perú no usa horario de verano: UTC-5 todo el año. Se usa un offset fijo para que
# "hoy" sea la fecha de Lima aunque el servidor (p. ej. Streamlit Cloud) esté en UTC.
LIMA_TZ = timezone(timedelta(hours=-5), name="America/Lima")


def hoy() -> date:
    return datetime.now(LIMA_TZ).date()


def ahora_iso() -> str:
    return datetime.now(LIMA_TZ).isoformat(timespec="seconds")


# --- Categorías -----------------------------------------------------------------
CAT_SUPER = "🛒 Supermercado"
CAT_RESTAURANTES = "🍽️ Restaurantes/Delivery"
CAT_VIVIENDA = "🏠 Vivienda/Servicios"
CAT_TRANSPORTE = "🚕 Transporte/Apps"
CAT_SALUD = "💊 Salud/Farmacia"
CAT_OCIO = "🎬 Ocio/Salidas"
CAT_SUSCRIPCIONES = "📱 Suscripciones"
CAT_PERSONALES = "🛍️ Compras Personales"
CAT_AHORRO = "💰 Ahorro/Inversión"
# Extraídas del histórico Inputs/gasto.xlsx (veterinaria, limpieza y regalos
# aparecen una y otra vez y no encajan en las 9 categorías base).
CAT_MASCOTAS = "🐾 Mascotas"
CAT_LIMPIEZA = "🧹 Limpieza/Hogar"
CAT_REGALOS = "🎁 Regalos/Familia"

CATEGORIAS_BASE = [
    CAT_SUPER,
    CAT_RESTAURANTES,
    CAT_VIVIENDA,
    CAT_TRANSPORTE,
    CAT_SALUD,
    CAT_OCIO,
    CAT_SUSCRIPCIONES,
    CAT_PERSONALES,
    CAT_AHORRO,
]
CATEGORIAS_EXCEL = [CAT_MASCOTAS, CAT_LIMPIEZA, CAT_REGALOS]
CATEGORIAS = CATEGORIAS_BASE + CATEGORIAS_EXCEL

# --- Tipos y pagadores --------------------------------------------------------------
TIPO_FIJO, TIPO_VARIABLE, TIPO_HORMIGA = "Fijo", "Variable", "Hormiga"
TIPOS = [TIPO_FIJO, TIPO_VARIABLE, TIPO_HORMIGA]

# En la base se guardan claves estables; los nombres visibles salen de la configuración,
# así renombrar a alguien no rompe el histórico.
P1, P2, COMPARTIDA = "P1", "P2", "Compartida"
PAGADORES = [P1, P2, COMPARTIDA]

MODO_50_50 = "50/50"
MODO_PROPORCIONAL = "Proporcional al sueldo"
MODOS_REPARTO = [MODO_50_50, MODO_PROPORCIONAL]

COLUMNAS = ["id", "fecha", "monto", "categoria", "pagado_por", "tipo", "detalle", "creado_en"]

CONFIG_DEFAULT: dict = {
    "p1_nombre": "Persona 1",
    "p2_nombre": "Persona 2",
    "p1_ingreso": 4500.0,
    "p2_ingreso": 4500.0,
    "modo_reparto": MODO_50_50,
    "categorias_activas": CATEGORIAS,
    # Categorías que paga cada quien para sí mismo: no entran al balance de pareja.
    "categorias_personales": [CAT_PERSONALES],
    # Gastos de restaurante/ocio por debajo de este monto se marcan como "Hormiga"
    # cuando no se elige el tipo.
    "umbral_hormiga": 15.0,
    "demo_cargado": False,
}

MESES = [
    "Enero", "Febrero", "Marzo", "Abril", "Mayo", "Junio",
    "Julio", "Agosto", "Septiembre", "Octubre", "Noviembre", "Diciembre",
]

# --- Colores (paleta categórica validada: azul, naranja, aqua) ------------------------
AZUL, NARANJA, AQUA = "#257de0", "#f47230", "#00b894"
GRIS_TEXTO, GRIS_SECUNDARIO, GRIS_GRILLA = "#191919", "#666666", "#e7e7e7"

COLOR_TIPO = {TIPO_FIJO: AZUL, TIPO_VARIABLE: AQUA, TIPO_HORMIGA: NARANJA}
COLOR_PAGADOR = {P1: AZUL, P2: NARANJA, COMPARTIDA: AQUA}
