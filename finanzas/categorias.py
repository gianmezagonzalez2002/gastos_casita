"""Autodetección de categoría y tipo de gasto a partir del texto del detalle.

Las palabras clave salen de dos fuentes:
  * Las ~220 descripciones distintas del histórico ``Inputs/gasto.xlsx``
    (p. ej. "taxi nieve", "analisis nieve", "luz del sur", "tottus", "cera delia").
  * Marcas y servicios habituales en Lima (Plaza Vea, Rappi, Cineplanet, Inkafarma...).

Si el detalle no se reconoce, la app le pide al usuario elegir la categoría a mano.
"""

from __future__ import annotations

import re
import unicodedata

from finanzas import constantes as C

# Orden = prioridad en caso de empate. Mascotas tiene prioridad alta: en el Excel
# "analisis nieve", "pastillas nieve" o "taxi nieve" son gastos de las mascotas,
# no de salud o transporte de la pareja.
PRIORIDAD_ALTA = {C.CAT_MASCOTAS}

PALABRAS_CLAVE: dict[str, list[str]] = {
    C.CAT_MASCOTAS: [
        "nieve", "neive", "chifle", "veterinaria", "veterinario", "vet", "social vet",
        "groomer", "groomers", "pharma pet", "gaseovet", "mascota", "perro", "gato",
        "croqueta", "ricocan", "dog chow", "arena para gato", "petshop", "pet shop",
    ],
    C.CAT_LIMPIEZA: [
        "lejia", "cera", "cera liquida", "sapolio", "papel higienico", "papel",
        "detergente", "lavavajilla", "lavavajillas", "esponja", "escoba", "trapeador",
        "bolsa de basura", "bolsas de basura", "limpiatodo", "ayudin", "jabon bolivar",
        "poet", "clorox", "limpieza", "delia", "tenedores", "pilas", "balanza",
        "filtro", "refrigeradora", "foco", "ferreteria", "sodimac", "promart",
    ],
    C.CAT_SALUD: [
        "farmacia", "inkafarma", "mifarma", "boticas", "botica", "clinica", "consulta",
        "cita", "medico", "doctor", "oftalmo", "cardio", "endocrino", "nutricionista",
        "analisis", "examen", "examen de sangre", "laboratorio", "pastillas",
        "medicina", "medicamento", "medicamentos", "remedio", "dentista", "odontologo",
        "seguro de salud", "eps", "rimac", "pacifico salud", "vacuna",
    ],
    C.CAT_VIVIENDA: [
        "luz", "luz del sur", "enel", "sedapal", "gas", "calidda", "solgas",
        "mantenimiento", "matenimiento", "municipalidad", "arbitrios", "predial",
        "impuestos", "alquiler", "gasfitero", "electricista", "pintada", "edificio",
        "internet", "movistar", "win", "fibra", "filtro de agua",
    ],
    C.CAT_SUSCRIPCIONES: [
        "netflix", "spotify", "disney", "max", "hbo", "prime video", "amazon prime",
        "youtube premium", "icloud", "google one", "chatgpt", "claude", "apple",
        "cel", "celular", "claro", "entel", "bitel", "recarga", "plan", "gimnasio",
        "smart fit", "suscripcion",
    ],
    C.CAT_TRANSPORTE: [
        "taxi", "taxis", "uber", "cabify", "didi", "indrive", "beat", "pasaje",
        "movilidad", "bus", "metropolitano", "corredor", "tren", "linea 1",
        "gasolina", "grifo", "primax", "repsol", "peaje", "estacionamiento", "cochera",
        "plin taxi",
    ],
    C.CAT_REGALOS: [
        "regalo", "regalos", "papel de regalo", "bolsa regalo", "flores", "cumple",
        "cumpleanos", "dia de la madre", "dia del padre", "navidad", "tio", "tia",
        "jardines de la paz", "misa", "vino",
    ],
    C.CAT_RESTAURANTES: [
        "rappi", "pedidos ya", "pedidosya", "delivery", "dominos", "domino",
        "papa johns", "papa jhons", "pizza", "pizza hut", "popeyes", "kfc",
        "mc donalds", "mcdonalds", "bembos", "norky", "pardos", "roky", "chifa",
        "ramen", "sushi", "tori", "cevicheria", "ceviche", "restaurante", "menu",
        "almuerzo", "cena", "pollo a la brasa", "starbucks", "cafe", "san antonio",
        "tanta", "la lucha", "milhoja", "milhojas", "postre", "torta", "maido",
        "hagen n daz", "helado", "piqueos", "sopas",
    ],
    C.CAT_SUPER: [
        "plaza vea", "tottus", "wong", "metro", "vivanda", "makro", "mass", "tambo",
        "oxxo", "mercado", "bodega", "tienda", "ojeda", "jokr", "minimarket",
        "panaderia", "pan", "pan de molde", "verdura", "verduras", "fruta", "frutas",
        "queso", "pollo", "pechuga", "carne", "huevos", "leche", "arroz", "palta",
        "zanahoria", "camote", "zapallo", "cebolla", "pina", "agua con gas", "jugo",
        "ketchup", "nutella", "nutela", "galleta", "ritz", "gaseosa", "inka cola",
        "inkacola", "inca kola", "incakola", "coca cola", "papitas", "chocman", "sublime", "cerveza",
    ],
    C.CAT_OCIO: [
        "cineplanet", "cinemark", "cine", "teatro", "concierto", "teleticket",
        "joinnus", "bar", "discoteca", "karaoke", "museo", "parque", "viaje",
        "hotel", "airbnb", "entrada", "salida",
    ],
    C.CAT_PERSONALES: [
        "ropa", "zapatillas", "polo", "medias", "saga", "falabella", "ripley", "oechsle",
        "zara", "h&m", "mall", "peluqueria", "barberia", "maquillaje", "perfume",
        "desodorante", "acondicionador", "shampoo", "bellaface", "cigarros",
    ],
    C.CAT_AHORRO: [
        "ahorro", "inversion", "fondo", "plazo fijo", "deposito", "afp voluntario",
        "fondo mutuo", "acciones", "cts",
    ],
}

# Gastos pequeños y frecuentes que "se escapan" sin darse cuenta.
PALABRAS_HORMIGA = [
    "gaseosa", "inka cola", "inkacola", "inca kola", "incakola", "coca cola", "agua con gas", "papitas",
    "galleta", "chocman", "sublime", "ritz", "helado", "cigarros", "cigarro",
    "cerveza", "snack", "snacks", "golosina", "chocolate", "caramelo", "chicle",
    "cafe", "starbucks", "piqueos", "hagen n daz", "jugo",
]

CATEGORIAS_FIJAS = {C.CAT_VIVIENDA, C.CAT_SUSCRIPCIONES, C.CAT_AHORRO}
CATEGORIAS_HORMIGA_POR_MONTO = {C.CAT_RESTAURANTES, C.CAT_OCIO}


def normalizar(texto: str | None) -> str:
    """Minúsculas, sin tildes y sin signos, para comparar con las palabras clave."""
    if not texto:
        return ""
    sin_tildes = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9&]+", " ", sin_tildes.lower()).strip()


def _patron(palabra: str) -> re.Pattern[str]:
    # Coincidencia por palabra completa, admitiendo plural ("pizza" -> "pizzas").
    return re.compile(rf"\b{re.escape(palabra)}(?:s|es)?\b")


_REGLAS = [
    (cat, palabra, _patron(normalizar(palabra)))
    for cat, palabras in PALABRAS_CLAVE.items()
    for palabra in palabras
]
_ORDEN = {cat: i for i, cat in enumerate(PALABRAS_CLAVE)}
_HORMIGA = [_patron(normalizar(p)) for p in PALABRAS_HORMIGA]


def inferir_categoria(detalle: str | None) -> str | None:
    """Devuelve la categoría más probable para el detalle, o None si no hay pistas.

    Gana la regla de mayor prioridad; a igual prioridad, la palabra clave más larga
    (así "agua con gas" gana a "gas" y "luz del sur" a "sur").
    """
    texto = normalizar(detalle)
    if not texto:
        return None
    mejor: tuple[int, int, int] | None = None
    mejor_cat = None
    for cat, palabra, patron in _REGLAS:
        if patron.search(texto):
            puntaje = (int(cat in PRIORIDAD_ALTA), len(palabra), -_ORDEN[cat])
            if mejor is None or puntaje > mejor:
                mejor, mejor_cat = puntaje, cat
    return mejor_cat


def inferir_tipo(categoria: str, detalle: str | None, monto: float, umbral_hormiga: float) -> str:
    """Fijo para servicios y suscripciones; Hormiga para antojos y montos chicos."""
    if categoria in CATEGORIAS_FIJAS:
        return C.TIPO_FIJO
    texto = normalizar(detalle)
    if texto and any(p.search(texto) for p in _HORMIGA):
        return C.TIPO_HORMIGA
    if categoria in CATEGORIAS_HORMIGA_POR_MONTO and monto <= umbral_hormiga:
        return C.TIPO_HORMIGA
    return C.TIPO_VARIABLE
