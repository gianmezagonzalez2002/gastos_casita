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


NOMBRE_APP = "Finanzas de casita"

# --- Categorías -----------------------------------------------------------------
# Solo la primera palabra con mayúscula inicial (norma de la RAE para títulos y rótulos).
CAT_SUPER = "🛒 Supermercado"
CAT_RESTAURANTES = "🍽️ Restaurantes/delivery"
CAT_VIVIENDA = "🏠 Vivienda/servicios"
CAT_TRANSPORTE = "🚕 Transporte/aplicativos"
CAT_SALUD = "💊 Salud/farmacia"
CAT_OCIO = "🎬 Ocio/salidas"
CAT_SUSCRIPCIONES = "📱 Suscripciones"
CAT_PERSONALES = "🛍️ Compras personales"
CAT_AHORRO = "💰 Ahorro/inversión"
# Extraídas del histórico Inputs/gasto.xlsx (veterinaria, limpieza y regalos
# aparecen una y otra vez y no encajan en las 9 categorías base).
CAT_MASCOTAS = "🐾 Mascotas"
CAT_LIMPIEZA = "🧹 Limpieza/hogar"
CAT_REGALOS = "🎁 Regalos/familia"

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
# La pone el bot cuando no sabe clasificar un gasto: mejor anotarlo así que perderlo.
CAT_PENDIENTE = "🏷️ Sin clasificar"

# Nombres usados en la primera versión: se traducen al leer, así los gastos ya
# guardados en la hoja de cálculo siguen sumando en la categoría correcta.
RENOMBRES = {
    "🍽️ Restaurantes/Delivery": CAT_RESTAURANTES,
    "🏠 Vivienda/Servicios": CAT_VIVIENDA,
    "🚕 Transporte/Apps": CAT_TRANSPORTE,
    "💊 Salud/Farmacia": CAT_SALUD,
    "🎬 Ocio/Salidas": CAT_OCIO,
    "🛍️ Compras Personales": CAT_PERSONALES,
    "💰 Ahorro/Inversión": CAT_AHORRO,
    "🧹 Limpieza/Hogar": CAT_LIMPIEZA,
    "🎁 Regalos/Familia": CAT_REGALOS,
}


def categoria_vigente(nombre: str) -> str:
    return RENOMBRES.get(nombre, nombre)


# --- Tipos y pagadores --------------------------------------------------------------
TIPO_FIJO, TIPO_VARIABLE, TIPO_HORMIGA = "Fijo", "Variable", "Hormiga"
TIPOS = [TIPO_FIJO, TIPO_VARIABLE, TIPO_HORMIGA]

# En la base se guardan claves estables; los nombres visibles salen de la configuración,
# así renombrar a alguien no rompe el histórico.
P1, P2, COMPARTIDA = "P1", "P2", "Compartida"
NOMBRE_COMPARTIDA = "Cuenta compartida"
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
