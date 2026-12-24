"""Pruebas del lector de comprobantes. La IA se simula: no hay red ni costo."""

import base64
import io
import json
from datetime import date
from types import SimpleNamespace

import pytest
from PIL import Image

from finanzas import constantes as C
from finanzas import lector
from finanzas.lector import DESCARTADO, DUPLICADO, LISTO, PARECIDO, REVISAR, ErrorLectura, Lectura, evaluar

HOY = date(2026, 12, 24)
YAPE = Lectura("yape", monto=18.5, fecha="2026-12-23", comercio="Juan P. Quispe", mensaje="taxi nieve",
               numero="01234567")
BOLETA = Lectura("boleta", monto=154.7, fecha="2026-12-22", comercio="Tottus", productos="abarrotes y verduras",
                 numero="B001-00012345", categoria=C.CAT_SUPER)


def cambiar(lectura, **cambios):
    return Lectura(**{**lectura.__dict__, **cambios})


def decidir(lectura, existentes=()):
    return evaluar(lectura, C.P2, "g1", existentes, HOY)


def foto(ancho=100, alto=60, exif=None):
    salida = io.BytesIO()
    Image.new("RGB", (ancho, alto), "white").save(salida, "JPEG", **({"exif": exif} if exif else {}))
    return salida.getvalue()


# --- Reglas -----------------------------------------------------------------------------------
def test_boleta_clara_queda_lista_y_calza_con_la_hoja():
    r = decidir(BOLETA)
    assert (r.estado, r.motivos) == (LISTO, [])
    assert list(r.gasto) == C.COLUMNAS
    assert r.gasto["categoria"] == C.CAT_SUPER and r.gasto["pagado_por"] == C.P2
    assert r.gasto["detalle"] == "Tottus · abarrotes y verduras"
    assert r.gasto["id"] == "doc-20261222-b001-00012345"


def test_la_nota_de_yape_manda_sobre_la_categoria_de_la_ia():
    r = decidir(cambiar(YAPE, categoria=C.CAT_TRANSPORTE))
    assert r.estado == LISTO and r.gasto["categoria"] == C.CAT_MASCOTAS


def test_el_mismo_comprobante_dos_veces_es_duplicado_aunque_lo_envie_el_otro():
    previo = evaluar(YAPE, C.P1, "g1", [], HOY).gasto
    assert decidir(YAPE, [previo]).estado == DUPLICADO


def test_boleta_y_yape_de_la_misma_compra_se_consultan():
    boleta = decidir(BOLETA).gasto
    r = decidir(cambiar(YAPE, monto=154.7, fecha="2026-12-23", mensaje=None, comercio="Tottus"), [boleta])
    assert r.estado == PARECIDO and "Se parece a otro gasto" in r.motivos[0]


@pytest.mark.parametrize("nuevo, estado", [
    (cambiar(YAPE, numero="01234999"), LISTO),  # dos taxis de S/ 18.50 el mismo día
    (cambiar(YAPE, numero=None), PARECIDO),  # el mismo pago, visto en el historial
    (cambiar(YAPE, numero=None, fecha="2026-12-20"), LISTO),
])
def test_cuando_dos_montos_iguales_son_el_mismo_gasto(nuevo, estado):
    assert decidir(nuevo, [decidir(YAPE).gasto]).estado == estado


def test_la_misma_boleta_con_un_digito_mal_leido_se_consulta():
    assert decidir(cambiar(BOLETA, numero="B001-00012346"), [decidir(BOLETA).gasto]).estado == PARECIDO


def test_recibo_mensual_con_el_mismo_suministro_no_es_duplicado():
    luz = Lectura("otro", monto=120, fecha="2026-11-20", comercio="Luz del Sur", numero="1234567")
    previo = decidir(luz).gasto
    r = decidir(cambiar(luz, fecha="2026-12-20"), [previo])
    assert r.estado == LISTO and r.gasto["tipo"] == C.TIPO_FIJO


def test_sin_numero_usa_un_id_nuevo():
    assert decidir(cambiar(YAPE, numero=None)).gasto["id"] == "g1"
    assert decidir(cambiar(YAPE, numero="12")).gasto["id"] == "g1"


@pytest.mark.parametrize("cambios, motivo", [
    ({"monto": None}, "monto"),
    ({"monto": 0}, "monto"),
    ({"fecha": None}, "fecha"),
    ({"fecha": "23/12/2026"}, "fecha"),
    ({"fecha": "2027-12-23"}, "futuro"),
    ({"fecha": "2025-12-23"}, "antigua"),
    ({"moneda": "USD"}, "soles"),
    ({"dudas": ["monto"]}, "seguro del monto"),
    ({"mensaje": None}, "categoría"),
])
def test_lo_dudoso_se_consulta(cambios, motivo):
    r = decidir(cambiar(YAPE, **cambios))
    assert r.estado == REVISAR and any(motivo in m for m in r.motivos)


def test_la_duda_de_la_fecha_no_se_repite():
    assert len(decidir(cambiar(YAPE, fecha=None, dudas=["fecha"])).motivos) == 1


def test_dolares_no_se_proponen_como_soles():
    r = decidir(cambiar(BOLETA, moneda="USD", monto=59.0))
    assert r.gasto is None and "US$ 59.00" in r.motivos[0]


def test_yape_recibido_no_es_gasto():
    r = decidir(cambiar(YAPE, sentido="cobro"))
    assert r.estado == DESCARTADO and r.gasto is None


# --- Imagen -----------------------------------------------------------------------------------
def abrir(bloque):
    return Image.open(io.BytesIO(base64.b64decode(bloque["source"]["data"])))


def test_la_foto_se_endereza_y_se_achica():
    girada = Image.Exif()
    girada[0x0112] = 6  # tomada con el celular de costado
    assert abrir(lector.preparar(foto(4000, 1000, girada))).size == (550, lector.LADO_MAXIMO)


def test_pdf_pasa_como_documento_y_lo_ilegible_avisa():
    assert lector.preparar(b"%PDF-1.7 ...")["type"] == "document"
    with pytest.raises(ErrorLectura, match="JPG"):
        lector.preparar(b"esto no es una imagen")


# --- Llamada a la IA --------------------------------------------------------------------------
def cliente_falso(texto, stop_reason="end_turn"):
    pedidos = []

    def create(**pedido):
        pedidos.append(pedido)
        return SimpleNamespace(stop_reason=stop_reason,
                               content=[SimpleNamespace(type="thinking"), SimpleNamespace(type="text", text=texto)])

    return SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)), pedidos=pedidos)


def test_leer_devuelve_los_pagos():
    cliente = cliente_falso(json.dumps({"comprobantes": [YAPE.__dict__, BOLETA.__dict__]}))
    assert lector.leer(foto(), cliente, hoy=HOY, nota="regalo") == [YAPE, BOLETA]
    pedido = cliente.pedidos[0]
    assert "2026-12-24" in pedido["system"] and "«regalo»" in pedido["messages"][0]["content"][1]["text"]


def test_solo_opus_lleva_respaldo_porque_haiku_no_lo_admite():
    cliente = cliente_falso('{"comprobantes": []}')
    assert lector.leer(foto(), cliente) == [] == lector.leer(foto(), cliente, lector.MODELO_PRECISO)
    haiku, opus = cliente.pedidos
    assert "fallbacks" not in haiku and opus["fallbacks"] == "default"


@pytest.mark.parametrize("texto, stop", [
    ("", "refusal"), ('{"compro', "max_tokens"), ('{"comprobantes": []}', "schema_enforcement_failed"),
    ("no es json", "end_turn"), ("[]", "end_turn"), ('{"comprobantes": [{"monto": 5}]}', "end_turn"),
    ('{"comprobantes": [{"tipo": "yape", "monto": "cinco"}]}', "end_turn"),
    ('{"comprobantes": [{"tipo": "yape", "categoria": "inventada"}]}', "end_turn"),
    ('{"comprobantes": [{"tipo": "yape", "dudas": ["el RUC"]}]}', "end_turn"),
])
def test_respuestas_invalidas_dan_un_error_claro(texto, stop):
    with pytest.raises(ErrorLectura):
        lector.leer(foto(), cliente_falso(texto, stop))
