"""Pruebas del bot. Meta y la IA se simulan; los gastos van a una base SQLite temporal."""

import hashlib
import hmac
import json
from datetime import date
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from bot import conversacion, whatsapp
from bot.conversacion import Bot, desempacar, empacar
from bot.servidor import crear_app, identificadores
from bot.whatsapp import Mensaje
from finanzas import constantes as C
from finanzas.almacenamiento import AlmacenamientoSQLite

HOY = date(2026, 12, 24)
ANA, LUIS = "51911111111", "51922222222"
YAPE = {"tipo": "yape", "monto": 18.5, "fecha": "2026-12-23", "comercio": "Juan P.", "mensaje": "taxi",
        "numero": "01234567"}
BOLETA = {"tipo": "boleta", "monto": 154.7, "fecha": "2026-12-22", "comercio": "Tottus", "numero": "B001-00012345",
          "categoria": C.CAT_SUPER}
NADA = {"monto": None, "fecha": None, "detalle": None, "categoria": None, "pagador": None}


class WhatsAppFalso:
    def __init__(self):
        self.enviados = []

    def _guardar(self, para, cuerpo, opciones=()):
        self.enviados.append(SimpleNamespace(para=para, cuerpo=cuerpo, opciones=list(opciones)))
        return f"bot-{len(self.enviados)}"

    def texto(self, para, cuerpo):
        return self._guardar(para, cuerpo)

    def botones(self, para, cuerpo, botones):
        assert len(botones) <= 3 and all(len(i) <= 256 and len(t) <= 20 for i, t in botones)
        return self._guardar(para, cuerpo, botones)

    def lista(self, para, cuerpo, boton, filas):
        assert len(filas) <= 10 and len(boton) <= 20 and all(len(i) <= 200 and len(t) <= 24 for i, t in filas)
        return self._guardar(para, cuerpo, filas)

    def escribiendo(self, id_mensaje):
        pass

    def descargar(self, id_archivo):
        return b"%PDF-1.7 prueba"


class Charla:
    """Un bot de prueba con atajos para escribirle y mirar lo que contesta."""

    def __init__(self, ruta):
        self.respuestas_ia, self.pedidos, self.n = [], [], 0
        self.almacen, self.wa = AlmacenamientoSQLite(ruta), WhatsAppFalso()
        self.almacen.guardar_config({"p1_nombre": "Ana", "p2_nombre": "Luis"})
        ia = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=self._ia)))
        self.bot = Bot(self.almacen, ia, self.wa, {ANA: C.P1, LUIS: C.P2}, hoy=lambda: HOY)

    def _ia(self, **pedido):
        self.pedidos.append(pedido)
        r = self.respuestas_ia.pop(0)
        if isinstance(r, Exception):
            raise r
        return SimpleNamespace(stop_reason="end_turn", content=[SimpleNamespace(type="text", text=json.dumps(r))])

    def mandar(self, tipo, ia=None, de=ANA, id_mensaje=None, **campos):
        self.n += 1
        if ia is not None:
            self.respuestas_ia.append(ia)
        antes = len(self.wa.enviados)
        self.bot.atender(Mensaje(id_mensaje or f"m{self.n}", de, tipo, **campos))
        return self.wa.enviados[antes:]

    def foto(self, *comprobantes, **k):
        return self.mandar("archivo", {"comprobantes": list(comprobantes)}, archivo="f", **k)

    def texto(self, texto, accion=None, gastos=(), cambios=None, **k):
        ia = accion and {"accion": accion, "gastos": [NADA | g for g in gastos], "cambios": NADA | (cambios or {})}
        return self.mandar("texto", ia, texto=texto, **k)

    def tocar(self, respuesta, titulo, **k):
        return self.mandar("boton", boton=next(i for i, t in respuesta.opciones if t == titulo), **k)

    @property
    def gastos(self):
        return {g["id"]: g for g in self.almacen.leer_gastos()}


@pytest.fixture
def charla(tmp_path):
    return Charla(tmp_path / "t.db")


# --- Fotos ------------------------------------------------------------------------------------
def test_foto_clara_se_anota_a_nombre_de_quien_la_manda(charla):
    [r] = charla.foto(YAPE, de=LUIS)
    [g] = charla.gastos.values()
    assert (g["monto"], g["pagado_por"], g["categoria"]) == (18.5, C.P2, C.CAT_TRANSPORTE)
    assert r.para == LUIS and "S/ 18.50" in r.cuerpo and "Pagó Luis" in r.cuerpo


def test_la_nota_de_la_foto_sirve_para_clasificar_y_para_la_cuenta_compartida(charla):
    [r] = charla.foto(YAPE | {"mensaje": None}, texto="veterinaria, cuenta compartida")
    assert "Con la cuenta compartida" in r.cuerpo
    [g] = charla.gastos.values()
    assert (g["categoria"], g["pagado_por"]) == (C.CAT_MASCOTAS, C.COMPARTIDA)
    charla.foto(BOLETA, texto="Compartida")
    assert charla.gastos["doc-20261222-b001-00012345"]["detalle"] == "Tottus"


def test_mandar_lo_mismo_dos_veces_no_duplica(charla):
    charla.foto(YAPE)
    [r] = charla.foto(YAPE, de=LUIS)
    assert "Ya estaba anotado" in r.cuerpo and len(charla.gastos) == 1


@pytest.mark.parametrize("reinicio", [False, True])
def test_meta_repite_el_aviso_y_no_pasa_nada(charla, reinicio):
    sin_numero = YAPE | {"numero": None}
    charla.foto(sin_numero, id_mensaje="igual")
    if reinicio:
        charla.bot._vistos.clear()
    assert charla.foto(sin_numero, id_mensaje="igual") == [] and len(charla.gastos) == 1


def test_boleta_y_yape_de_la_misma_compra(charla):
    charla.foto(BOLETA)
    yape = YAPE | {"monto": 154.7, "comercio": "Tottus", "mensaje": None}
    [pregunta] = charla.foto(yape)
    assert "¿Es otro gasto o el mismo?" in pregunta.cuerpo and len(charla.gastos) == 1
    charla.tocar(pregunta, "Es el mismo")
    assert len(charla.gastos) == 1
    charla.tocar(pregunta, "Es otro, anótalo")
    charla.tocar(pregunta, "Es otro, anótalo")  # doble toque
    assert len(charla.gastos) == 2 and charla.gastos["yape-20261223-01234567"]["monto"] == 154.7


def test_sin_categoria_se_anota_igual_y_se_pregunta(charla):
    [r] = charla.foto(YAPE | {"mensaje": None})
    assert [g["categoria"] for g in charla.gastos.values()] == [C.CAT_PENDIENTE]
    [mas] = charla.tocar(r, "Más categorías…")
    [fin] = charla.tocar(mas, "Regalos/familia")
    assert [g["categoria"] for g in charla.gastos.values()] == [C.CAT_REGALOS] and "Corregido" in fin.cuerpo


def test_todas_las_categorias_se_pueden_elegir(charla):
    [r] = charla.foto(YAPE | {"mensaje": None})
    [mas] = charla.tocar(r, "Más categorías…")
    ofrecidas = [i.split("|")[2] for i, _ in r.opciones + mas.opciones if i.startswith("cat|")]
    assert ofrecidas == C.CATEGORIAS


def test_historial_anota_lo_nuevo_y_omite_lo_repetido(charla):
    charla.foto(YAPE)
    linea = {"tipo": "yape", "numero": None, "mensaje": None}
    [r] = charla.foto(linea | {"monto": 18.5, "fecha": "2026-12-23", "comercio": "Juan P."},
                      linea | {"monto": 84.9, "fecha": "2026-12-21", "comercio": "Pardos Chicken"},
                      linea | {"monto": 60, "fecha": "2026-12-22", "comercio": "Rosa", "sentido": "cobro"})
    assert "Anoté 1 pago" in r.cuerpo and "parecen ya registrados" in r.cuerpo and "Omití 1" in r.cuerpo
    assert sorted(g["monto"] for g in charla.gastos.values()) == [18.5, 84.9]


@pytest.mark.parametrize("comprobantes, dice", [
    ([], "No veo un comprobante"),
    ([YAPE | {"sentido": "cobro"}], "no un gasto"),
    ([BOLETA | {"moneda": "USD"}], "No está en soles"),
    ([BOLETA | {"monto": None}], "No se ve el monto"),
])
def test_lo_que_no_se_puede_anotar_se_explica(charla, comprobantes, dice):
    [r] = charla.foto(*comprobantes)
    assert dice in r.cuerpo and not charla.gastos


def test_avisa_si_no_ve_la_fecha_y_si_es_personal(charla):
    [r] = charla.foto(BOLETA | {"fecha": None, "categoria": C.CAT_PERSONALES, "comercio": "Skechers"})
    assert "No se ve la fecha" in r.cuerpo and "no se reparte" in r.cuerpo and len(charla.gastos) == 1


# --- Textos -----------------------------------------------------------------------------------
def test_anotar_por_escrito(charla):
    charla.texto("almuerzo 25 y taxi 10 de la compartida", "anotar",
                 [{"monto": 25, "detalle": "almuerzo"}, {"monto": 10, "detalle": "taxi", "pagador": "compartida"}])
    a, b = charla.gastos.values()
    assert (a["categoria"], a["fecha"], a["pagado_por"]) == (C.CAT_RESTAURANTES, "2026-12-24", C.P1)
    assert (b["categoria"], b["pagado_por"]) == (C.CAT_TRANSPORTE, C.COMPARTIDA)


def test_mismo_monto_el_mismo_dia_por_escrito(charla):
    charla.texto("taxi 10", "anotar", [{"monto": 10, "detalle": "taxi"}])
    charla.texto("pan 10", "anotar", [{"monto": 10, "detalle": "pan"}])
    assert len(charla.gastos) == 2
    [r] = charla.texto("taxi 10", "anotar", [{"monto": 10, "detalle": "taxi"}])
    assert "¿Es otro gasto o el mismo?" in r.cuerpo and len(charla.gastos) == 2


def test_sin_monto_pregunta(charla):
    [r] = charla.texto("fui al cine", "anotar", [{"detalle": "cine"}])
    assert "¿Cuánto fue?" in r.cuerpo and not charla.gastos


def test_corregir_el_ultimo(charla):
    charla.foto(YAPE)
    charla.texto("lo pagó Luis, fueron 20 y era cine", "corregir",
                 cambios={"monto": 20, "pagador": "pareja", "categoria": C.CAT_OCIO, "fecha": "2026-12-20"})
    [g] = charla.gastos.values()
    assert (g["monto"], g["pagado_por"], g["categoria"], g["fecha"]) == (20, C.P2, C.CAT_OCIO, "2026-12-20")
    assert g["detalle"] == "taxi · Juan P." and "S/ 18.50" in charla.pedidos[-1]["system"]


def test_corregir_respondiendo_a_un_mensaje_anterior(charla):
    charla.foto(YAPE)  # el bot contesta con el mensaje bot-1
    charla.foto(BOLETA)
    charla.texto("fueron 19", "corregir", cambios={"monto": 19}, cita="bot-1")
    assert charla.gastos["yape-20261223-01234567"]["monto"] == 19
    assert charla.gastos["doc-20261222-b001-00012345"]["monto"] == 154.7


@pytest.mark.parametrize("cambios", [{}, {"monto": 0}, {"monto": -5}, {"fecha": "2027-01-05"}, {"fecha": "ayer"}])
def test_correccion_invalida_no_cambia_nada(charla, cambios):
    charla.foto(YAPE)
    antes = charla.gastos
    [r] = charla.texto("cámbialo", "corregir", cambios=cambios)
    assert r.cuerpo.startswith("🤔") and charla.gastos == antes


def test_borrar_solo_quita_lo_propio_y_se_puede_deshacer(charla):
    charla.foto(YAPE)
    charla.foto(BOLETA, de=LUIS)
    antes = charla.gastos
    [r] = charla.texto("borrar")
    assert list(charla.gastos) == ["doc-20261222-b001-00012345"]
    charla.tocar(r, "Deshacer")
    sin_hora = [{k: v for k, v in g.items() if k != "creado_en"} for g in charla.gastos.values()]
    assert all({k: v for k, v in g.items() if k != "creado_en"} in sin_hora for g in antes.values())


def test_tras_un_reinicio_encuentra_el_ultimo_en_la_hoja(charla):
    charla.foto(YAPE)
    charla.bot._ultimo.clear()
    charla.texto("Bórralo")
    assert not charla.gastos


def test_borrar_sin_gastos(charla):
    [r] = charla.texto("borrar")
    assert "No encuentro" in r.cuerpo


def test_resumen_y_ayuda_no_gastan_ia(charla):
    charla.foto(BOLETA)
    [r] = charla.texto("Resumen")
    assert "S/ 154.70" in r.cuerpo and "Luis le debe S/ 77.35 a Ana" in r.cuerpo
    [r] = charla.texto("hola")
    assert "foto de una boleta" in r.cuerpo and len(charla.pedidos) == 1


# --- Fallas -----------------------------------------------------------------------------------
def test_a_un_desconocido_no_se_le_responde(charla):
    assert charla.mandar("texto", de="51900000000", texto="resumen") == []


def error_ia(estado):
    pedido = httpx2.Request("POST", "https://x")
    return anthropic.APIStatusError("x", response=httpx2.Response(estado, request=pedido), body=None)


@pytest.mark.parametrize("falla, dice", [
    (error_ia(401), "saldo"), (error_ia(529), "unos minutos"), (RuntimeError("x"), "Algo falló"),
])
def test_si_algo_falla_lo_dice(charla, falla, dice):
    [r] = charla.mandar("archivo", falla, archivo="f")
    assert dice in r.cuerpo and not charla.gastos


def test_si_no_se_descarga_la_foto_lo_dice(charla, monkeypatch):
    def descargar(_):
        raise whatsapp.requests.ConnectionError

    monkeypatch.setattr(charla.wa, "descargar", descargar)
    [r] = charla.mandar("archivo", archivo="f")
    assert "no anoté nada" in r.cuerpo and not charla.gastos


def test_audio(charla):
    [r] = charla.mandar("otro")
    assert "audios" in r.cuerpo


def test_un_gasto_cabe_en_un_boton():
    g = {"id": "doc-20261222-" + "9" * 30, "fecha": "2026-12-22", "monto": 12345.6, "categoria": C.CAT_RESTAURANTES,
         "pagado_por": C.COMPARTIDA, "detalle": "🍕|ñ" * 26}
    boton = empacar(g)
    assert conversacion._largo(boton) <= 256
    vuelta = desempacar(boton, 15)
    assert {k: vuelta[k] for k in g if k != "detalle"} == {k: v for k, v in g.items() if k != "detalle"}
    assert g["detalle"].replace("|", "/").startswith(vuelta["detalle"])


# --- Servidor ----------------------------------------------------------------------------------
def aviso(*mensajes):
    return {"object": "whatsapp_business_account", "entry": [{"changes": [{"field": "messages", "value": {
        "messages": list(mensajes)}}]}]}


@pytest.fixture
def web():
    recibidos = []
    app = crear_app(SimpleNamespace(atender=recibidos.append), "secreto", "clave")
    cliente = app.test_client()

    def enviar(cuerpo, secreto="secreto"):
        datos = json.dumps(cuerpo).encode()
        firma = "sha256=" + hmac.new(secreto.encode(), datos, hashlib.sha256).hexdigest()
        return cliente.post("/webhook", data=datos, headers={"X-Hub-Signature-256": firma}).status_code

    return SimpleNamespace(cliente=cliente, enviar=enviar, recibidos=recibidos)


def test_verificacion_de_meta(web):
    ruta = "/webhook?hub.mode=subscribe&hub.challenge=123&hub.verify_token="
    assert web.cliente.get(ruta + "clave").data == b"123"
    assert web.cliente.get(ruta + "ótra").status_code == 403


def test_solo_se_aceptan_avisos_firmados_por_meta(web):
    m = {"id": "1", "from": ANA, "type": "text", "text": {"body": "hola"}}
    assert web.enviar(aviso(m), "otro") == 401
    assert web.cliente.post("/webhook", json=aviso(m)).status_code == 401
    assert web.recibidos == []
    assert web.enviar(aviso(m)) == 200 and web.recibidos == [Mensaje("1", ANA, "texto", "hola")]


def test_formatos_de_mensaje(web):
    assert web.enviar(aviso(
        {"id": "1", "from": ANA, "type": "image", "image": {"id": "f1", "caption": " cena "}},
        {"id": "2", "from_user_id": "PE.99", "type": "document", "document": {"id": "f2", "filename": "x.pdf"}},
        {"id": "3", "from": ANA, "type": "interactive", "context": {"id": "bot-1"},
         "interactive": {"type": "list_reply", "list_reply": {"id": "cat|g1|x", "title": "x"}}},
        {"id": "4", "from": ANA, "type": "audio", "audio": {"id": "a"}},
        {"id": "5", "from": ANA, "type": "reaction", "reaction": {"emoji": "👍"}},
        {"id": "6", "from": ANA, "type": "text"},
    )) == 200
    assert web.recibidos == [
        Mensaje("1", ANA, "archivo", "cena", archivo="f1"), Mensaje("2", "PE.99", "archivo", archivo="f2"),
        Mensaje("3", ANA, "boton", boton="cat|g1|x", cita="bot-1"), Mensaje("4", ANA, "otro"),
        Mensaje("5", ANA, "reaccion"),
    ]
    entregado = {"entry": [{"changes": [{"value": {"statuses": [{"status": "read"}]}}]}]}
    assert web.enviar(entregado) == 200 and web.enviar({}) == 200 and len(web.recibidos) == 5


def test_identificadores():
    assert identificadores("987 654 321, +51 911-111-111,PE.99") == ["51987654321", "51911111111", "PE.99"]


def test_enviar_no_revienta_si_whatsapp_falla(monkeypatch):
    pedidos = []

    def post(url, **k):
        pedidos.append((url, k["json"]))
        if len(pedidos) == 1:
            raise whatsapp.requests.ConnectionError
        return SimpleNamespace(ok=len(pedidos) > 2, status_code=401, text="x", json=lambda: {"messages": [{"id": "w"}]})

    monkeypatch.setattr(whatsapp.requests, "post", post)
    wa = whatsapp.WhatsApp("t", "111")
    assert [wa.texto(ANA, "a"), wa.texto(ANA, "b"), wa.texto("PE.99", "c")] == [None, None, "w"]
    assert pedidos[0][0] == "https://graph.facebook.com/v27.0/111/messages"
    assert pedidos[0][1]["to"] == ANA and pedidos[2][1]["recipient"] == "PE.99" and "to" not in pedidos[2][1]
