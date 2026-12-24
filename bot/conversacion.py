"""Qué hace el bot con cada mensaje: anotar, preguntar, corregir, borrar o resumir.

No guarda conversaciones. Los botones llevan dentro todo lo necesario para actuar, así que
siguen funcionando aunque el servidor se haya reiniciado entre un mensaje y otro.
"""

from __future__ import annotations

import hashlib
import logging
import threading
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import replace
from datetime import date

import anthropic
import requests

from bot import textos
from bot.whatsapp import MAX_FILAS, MAX_ID_BOTON, Mensaje, WhatsApp
from finanzas import constantes as C
from finanzas import lector
from finanzas import logica as L
from finanzas.almacenamiento import Almacenamiento
from finanzas.categorias import inferir_tipo, normalizar
from finanzas.lector import DESCARTADO, DUPLICADO, PARECIDO, Lectura, Resultado

log = logging.getLogger("bot")

AYUDA = """¡Hola! Anoto sus gastos en Finanzas de casita. 🏡

📸 Mándame la *foto de una boleta* o la *captura de un yape*. También leo el historial de Yape y archivos PDF.
✍️ O escríbeme: «almuerzo 25», «taxi 12.50 ayer», «luz 120 compartida».

*Para corregir el último gasto:* «era restaurante», «fueron 45», «fue el 21/12», «lo pagó mi pareja».
*Para quitarlo:* «borrar».
*Para saber cómo van:* «resumen».

Si respondes a un mensaje mío, corrijo ese gasto."""

MEMORIA = 500  # mensajes recientes que se recuerdan


def _recordar(memoria: OrderedDict, clave: str, valor) -> None:
    memoria[clave] = valor
    while len(memoria) > MEMORIA:
        memoria.popitem(last=False)


def _largo(texto: str) -> int:
    return len(texto.encode("utf-16-le")) // 2  # como cuenta los emojis la mayoría de sistemas


def empacar(gasto: dict) -> str:
    """Mete un gasto en el id de un botón, para anotarlo si lo tocan."""
    fijo = "|".join(["si", gasto["id"], gasto["fecha"], f"{gasto['monto']:.2f}", gasto["pagado_por"],
                     gasto["categoria"], ""])
    detalle = gasto["detalle"].replace("|", "/")
    while detalle and _largo(fijo + detalle) > MAX_ID_BOTON:
        detalle = detalle[:-1]
    return fijo + detalle


def desempacar(boton: str, umbral: float) -> dict:
    _, id_gasto, fecha, monto, pagador, categoria, detalle = boton.split("|", 6)
    return {"id": id_gasto, "fecha": fecha, "monto": float(monto), "categoria": categoria, "pagado_por": pagador,
            "tipo": inferir_tipo(categoria, detalle, float(monto), umbral), "detalle": detalle,
            "creado_en": C.ahora_iso()}


class Bot:
    def __init__(self, almacen: Almacenamiento, ia, whatsapp: WhatsApp, personas: dict[str, str],
                 modelo: str = lector.MODELO, hoy: Callable[[], date] = C.hoy):
        """``personas``: identificador de WhatsApp → C.P1 o C.P2. A nadie más se le responde."""
        self.almacen, self.ia, self.wa, self.personas = almacen, ia, whatsapp, personas
        self.modelo, self.hoy = modelo, hoy
        self._candado = threading.Lock()  # leer la hoja, decidir y escribir: de uno en uno
        self._vistos: OrderedDict[str, bool] = OrderedDict()  # Meta puede entregar dos veces lo mismo
        self._enviados: OrderedDict[str, str] = OrderedDict()  # mensaje del bot → gasto del que habla
        self._ultimo: dict[str, str] = {}  # persona → su último gasto

    # --- Entrada ------------------------------------------------------------------------------
    def atender(self, m: Mensaje) -> None:
        persona = self.personas.get(m.remitente)
        if not persona:
            # Un número se registra incompleto; el identificador de Meta hace falta para configurarlo.
            visible = f"termina en {m.remitente[-4:]}" if m.remitente.isdigit() else m.remitente
            log.warning("Mensaje de alguien que no está en la lista (%s); no respondo.", visible)
            return
        with self._candado:
            if m.id in self._vistos:
                return
            _recordar(self._vistos, m.id, True)
        if m.tipo == "reaccion":
            return
        self.wa.escribiendo(m.id)
        try:
            {"archivo": self._archivo, "texto": self._texto, "boton": self._boton}.get(m.tipo, self._otro)(m, persona)
        except lector.ErrorLectura as exc:
            self.wa.texto(m.remitente, f"🤔 {exc}")
        except anthropic.APIError as exc:
            log.error("Falló la IA: %s", type(exc).__name__)
            cuenta = isinstance(exc, anthropic.APIStatusError) and exc.status_code in (400, 401, 402, 403)
            self.wa.texto(m.remitente, "😕 No anoté nada: la IA no me respondió. " + (
                "Revisen el saldo y la llave de Anthropic." if cuenta else "Inténtalo otra vez en unos minutos."))
        except Exception:
            log.exception("Falló al atender un mensaje de tipo %s", m.tipo)
            self.wa.texto(m.remitente, "😕 Algo falló y quizá no quedó anotado. Escríbeme «resumen» para revisarlo "
                                       "o inténtalo otra vez.")

    def _otro(self, m: Mensaje, persona: str) -> None:
        self.wa.texto(m.remitente, "Todavía no entiendo audios, videos ni stickers. "
                                   "Mándame una foto o escríbeme, por ejemplo, «almuerzo 25».")

    def _config(self) -> dict:
        cfg = {**C.CONFIG_DEFAULT, **self.almacen.leer_config()}
        for clave in ("categorias_activas", "categorias_personales"):
            cfg[clave] = list(dict.fromkeys(C.categoria_vigente(c) for c in cfg[clave]))
        cfg["categorias_activas"] = cfg["categorias_activas"] or C.CATEGORIAS
        cfg["umbral_hormiga"] = L.a_numero(cfg["umbral_hormiga"])
        cfg["nombres"] = {C.P1: cfg["p1_nombre"], C.P2: cfg["p2_nombre"]}
        return cfg

    # --- Fotos y PDF ----------------------------------------------------------------------------
    def _archivo(self, m: Mensaje, persona: str) -> None:
        cfg = self._config()
        try:
            datos = self.wa.descargar(m.archivo)
        except (requests.RequestException, KeyError, ValueError) as exc:
            log.error("No se pudo descargar un archivo: %s", type(exc).__name__)
            raise lector.ErrorLectura("No pude descargar el archivo, así que no anoté nada. Envíalo otra vez.") from exc
        lecturas = lector.leer(datos, self.ia, self.modelo, self.hoy(),
                               cfg["categorias_activas"], m.texto)
        if not lecturas:
            self.wa.texto(m.remitente, "No veo un comprobante de pago en esa imagen. Si es una boleta, "
                                       "tómale otra foto completa y de cerca.")
            return
        compartida = "compartida" in normalizar(m.texto).split()
        if len(lecturas) == 1 and not (compartida and len(m.texto.split()) <= 2):
            lecturas = [replace(lecturas[0], mensaje=lecturas[0].mensaje or m.texto or None)]
        pagador = C.COMPARTIDA if compartida else persona
        self._anotar(m, persona, [(lectura, pagador) for lectura in lecturas], "wa", cfg)

    def _anotar(self, m: Mensaje, persona: str, pagos: list[tuple[Lectura, str]], origen: str, cfg: dict) -> None:
        huella = hashlib.sha256(m.id.encode()).hexdigest()[:12]
        # El id sale del mensaje: si Meta lo entrega otra vez tras un reinicio, no se duplica.
        ids = [f"{origen}-{huella}-{n}" for n in range(len(pagos))]
        with self._candado:
            existentes = self.almacen.leer_gastos()
            resultados = [lector.evaluar(lectura, pagador, id_nuevo, existentes, self.hoy(), cfg["umbral_hormiga"])
                          for (lectura, pagador), id_nuevo in zip(pagos, ids)]
            nuevos = {r.gasto["id"]: r.gasto for r in resultados if r.estado in (lector.LISTO, lector.REVISAR)
                      and r.gasto}
            self.almacen.agregar_gastos(list(nuevos.values()))
        if all(r.estado == DUPLICADO and r.gasto["id"] in ids for r in resultados):
            return  # es el mismo mensaje, repetido por Meta: ya se respondió
        if nuevos:
            self._ultimo[persona] = list(nuevos)[-1]
        if len(resultados) == 1:
            self._responder_uno(m.remitente, resultados[0], cfg)
        else:
            self._responder_varios(m.remitente, resultados, list(nuevos.values()), cfg)

    # --- Respuestas -----------------------------------------------------------------------------
    @staticmethod
    def _linea(g: dict) -> str:
        return f"{date.fromisoformat(g['fecha']):%d/%m} · S/ {g['monto']:,.2f} · {g['detalle'] or g['categoria']}"

    def _responder_uno(self, para: str, r: Resultado, cfg: dict) -> None:
        g = r.gasto
        if r.estado == DESCARTADO:
            self.wa.texto(para, f"🚫 No lo anoté. {r.motivos[0]}")
        elif r.estado == DUPLICADO:
            self.wa.texto(para, f"♻️ Ya estaba anotado: {self._linea(g)}.")
        elif g is None:
            self.wa.texto(para, f"❓ No lo anoté. {r.motivos[0]} Escríbemelo en soles, por ejemplo «hosting 225».")
        elif r.estado == PARECIDO:
            self.wa.botones(para, f"❓ {self._linea(g)}\n\n{' '.join(r.motivos)} ¿Es otro gasto o el mismo?",
                            [(empacar(g), "Es otro, anótalo"), ("no", "Es el mismo")])
        else:
            self._mostrar(para, "✅ Anotado", g, cfg, r.motivos)

    def _responder_varios(self, para: str, resultados: list[Resultado], nuevos: list[dict], cfg: dict) -> None:
        partes = []
        if nuevos:
            partes.append(f"✅ *Anoté {len(nuevos)} {'pago' if len(nuevos) == 1 else 'pagos'}*\n"
                          + "\n".join(f"• {self._linea(g)}" for g in nuevos))
        repetidos = [r.gasto for r in resultados if r.estado in (DUPLICADO, PARECIDO)]
        if repetidos:
            partes.append("♻️ *No los anoté porque parecen ya registrados*\n"
                          + "\n".join(f"• {self._linea(g)}" for g in repetidos)
                          + "\nSi alguno es otro gasto, escríbemelo.")
        cobros = sum(r.estado == DESCARTADO for r in resultados)
        if cobros:
            partes.append(f"🚫 Omití {cobros} por ser dinero recibido.")
        ilegibles = sum(r.estado == lector.REVISAR and r.gasto is None for r in resultados)
        if ilegibles:
            partes.append(f"❓ No pude leer el monto en soles de {ilegibles}. Escríbemelos, por favor.")
        self.wa.texto(para, "\n\n".join(partes))
        for g in nuevos:
            if g["categoria"] == C.CAT_PENDIENTE:
                self._preguntar_categoria(para, g, f"{self._linea(g)}\n\n¿En qué categoría va?", cfg)

    def _mostrar(self, para: str, titulo: str, g: dict, cfg: dict, motivos: list[str] = ()) -> None:
        nombre = cfg["nombres"].get(g["pagado_por"])
        lineas = [f"{titulo}: *S/ {g['monto']:,.2f}* · {g['categoria']}", g["detalle"],
                  f"{date.fromisoformat(g['fecha']):%d/%m/%Y} · {f'Pagó {nombre}' if nombre else 'Con la cuenta compartida'}"]
        if g["categoria"] in cfg["categorias_personales"]:
            lineas.append("👤 Es personal: no se reparte entre los dos.")
        pendiente = g["categoria"] == C.CAT_PENDIENTE
        avisos = [a for a in motivos if not (pendiente and "categoría" in a)]
        if avisos:
            lineas.append(f"\n⚠️ {' '.join(avisos)} Si no es así, escríbeme la corrección, "
                          "por ejemplo «fue el 21/12» o «fueron 45».")
        cuerpo = "\n".join(linea for linea in lineas if linea)
        if pendiente:
            self._preguntar_categoria(para, g, f"{cuerpo}\n\n¿En qué categoría va?", cfg)
        else:
            enviado = self.wa.botones(para, cuerpo, [(f"cat?|{g['id']}|0", "Cambiar categoría"),
                                                     (f"del|{g['id']}", "Borrar")])
            if enviado:
                _recordar(self._enviados, enviado, g["id"])

    def _preguntar_categoria(self, para: str, g: dict, cuerpo: str, cfg: dict, desde: int = 0) -> None:
        # Meta permite 10 filas por lista; si hay más categorías, la última fila abre las siguientes.
        resto = cfg["categorias_activas"][desde:]
        visibles = resto if len(resto) <= MAX_FILAS else resto[:MAX_FILAS - 1]
        filas = [(f"cat|{g['id']}|{c}", _sin_emoji(c)) for c in visibles]
        if len(visibles) < len(resto):
            filas.append((f"cat?|{g['id']}|{desde + len(visibles)}", "Más categorías…"))
        enviado = self.wa.lista(para, cuerpo, "Elegir categoría", filas)
        if enviado:
            _recordar(self._enviados, enviado, g["id"])

    # --- Botones --------------------------------------------------------------------------------
    def _boton(self, m: Mensaje, persona: str) -> None:
        accion, _, resto = m.boton.partition("|")
        cfg = self._config()
        if accion == "no":
            self.wa.texto(m.remitente, "👌 Listo, no lo anoté.")
        elif accion == "si":
            gasto = desempacar(m.boton, cfg["umbral_hormiga"])
            with self._candado:
                repetido = any(str(g["id"]) == gasto["id"] for g in self.almacen.leer_gastos())
                if not repetido:
                    self.almacen.agregar_gastos([gasto])
            self._ultimo[persona] = gasto["id"]
            self._mostrar(m.remitente, "♻️ Ya estaba anotado" if repetido else "✅ Anotado", gasto, cfg)
        elif accion == "del":
            self._borrar(m.remitente, resto)
        elif accion == "cat?":
            id_gasto, _, desde = resto.partition("|")
            if gasto := self._buscar(id_gasto):
                self._preguntar_categoria(m.remitente, gasto, f"{self._linea(gasto)}\n\n¿En qué categoría va?", cfg,
                                          int(desde or 0))
            else:
                self.wa.texto(m.remitente, "Ese gasto ya no está en la lista.")
        elif accion == "cat":
            id_gasto, _, categoria = resto.partition("|")
            self._corregir(m.remitente, persona, id_gasto, textos.Datos(categoria=categoria), cfg)

    # --- Textos ---------------------------------------------------------------------------------
    def _texto(self, m: Mensaje, persona: str) -> None:
        directo = {"borrar": textos.BORRAR, "borralo": textos.BORRAR, "resumen": textos.RESUMEN,
                   "ayuda": textos.AYUDA, "hola": textos.AYUDA}.get(normalizar(m.texto))
        cfg = self._config()
        gasto = None if directo in (textos.RESUMEN, textos.AYUDA) else self._gasto_aludido(m, persona)
        if directo:
            orden = textos.Orden(directo)
        else:
            pareja = C.P2 if persona == C.P1 else C.P1
            ultimo = f"{self._linea(gasto)} · {gasto['categoria']}" if gasto else "ninguno"
            orden = textos.interpretar(m.texto, self.ia, self.modelo, self.hoy(), cfg["categorias_activas"],
                                       cfg["nombres"][persona], cfg["nombres"][pareja], ultimo)
        if orden.accion == textos.ANOTAR:
            self._anotar_escrito(m, persona, orden.gastos, cfg)
        elif orden.accion == textos.RESUMEN:
            self.wa.texto(m.remitente, self._resumen(cfg))
        elif orden.accion == textos.AYUDA:
            self.wa.texto(m.remitente, AYUDA)
        elif gasto is None:
            self.wa.texto(m.remitente, "No encuentro un gasto tuyo reciente.")
        elif orden.accion == textos.BORRAR:
            self._borrar(m.remitente, gasto["id"])
        else:
            self._corregir(m.remitente, persona, gasto["id"], orden.cambios, cfg)

    def _anotar_escrito(self, m: Mensaje, persona: str, gastos: list[textos.Datos], cfg: dict) -> None:
        if not gastos:
            raise lector.ErrorLectura(textos.NO_ENTENDI)
        if any(not g.monto or g.monto <= 0 for g in gastos):
            self.wa.texto(m.remitente, "¿Cuánto fue? Escríbemelo todo junto, por ejemplo «taxi 12».")
            return
        pagos = [(Lectura("otro", monto=g.monto, fecha=g.fecha or self.hoy().isoformat(), mensaje=g.detalle,
                          categoria=g.categoria), self._pagador(g.pagador, persona)) for g in gastos]
        self._anotar(m, persona, pagos, lector.ORIGEN_TEXTO, cfg)

    @staticmethod
    def _pagador(dicho: str | None, persona: str) -> str:
        if dicho == "compartida":
            return C.COMPARTIDA
        if dicho == "pareja":
            return C.P2 if persona == C.P1 else C.P1
        return persona

    # --- Gastos ya anotados -----------------------------------------------------------------------
    def _gastos(self) -> list[dict]:
        df = L.limpiar_gastos(self.almacen.leer_gastos())
        return df.assign(fecha=df["fecha"].dt.strftime("%Y-%m-%d")).to_dict("records")

    def _buscar(self, id_gasto: str) -> dict | None:
        return next((g for g in self._gastos() if g["id"] == id_gasto), None)

    def _gasto_aludido(self, m: Mensaje, persona: str) -> dict | None:
        """El gasto del mensaje citado; si no citó ninguno, el último de quien escribe."""
        gastos = {g["id"]: g for g in self._gastos()}
        if m.cita in self._enviados:
            return gastos.get(self._enviados[m.cita])
        if self._ultimo.get(persona) in gastos:
            return gastos[self._ultimo[persona]]
        propios = [g for g in gastos.values() if g["pagado_por"] in (persona, C.COMPARTIDA)
                   and not g["id"].startswith("demo-")]
        return max(propios, key=lambda g: g["creado_en"], default=None)

    def _borrar(self, para: str, id_gasto: str) -> None:
        with self._candado:
            gasto = self._buscar(id_gasto)
            if gasto:
                self.almacen.eliminar_gastos([id_gasto])
        if gasto:
            self.wa.botones(para, f"🗑️ Borré: {self._linea(gasto)}.", [(empacar(gasto), "Deshacer")])
        else:
            self.wa.texto(para, "Ese gasto ya no está en la lista.")

    def _corregir(self, para: str, persona: str, id_gasto: str, d: textos.Datos, cfg: dict) -> None:
        if d.monto is not None and d.monto <= 0:
            raise lector.ErrorLectura("El monto debe ser mayor que cero.")
        if d.fecha and date.fromisoformat(d.fecha) > self.hoy():
            raise lector.ErrorLectura("Esa fecha todavía no llega. Escríbemela así: «fue el 21/12».")
        cambios = {"monto": round(float(d.monto), 2) if d.monto is not None else None, "fecha": d.fecha,
                   "categoria": d.categoria, "detalle": d.detalle and d.detalle[:80],
                   "pagado_por": self._pagador(d.pagador, persona) if d.pagador else None}
        cambios = {k: v for k, v in cambios.items() if v is not None}
        if not cambios:
            raise lector.ErrorLectura("No entendí qué corregir. Escríbeme, por ejemplo, «era restaurante» "
                                      "o «fueron 45».")
        with self._candado:
            gasto = self._buscar(id_gasto)
            if gasto:
                gasto.update(cambios)
                if cambios.keys() & {"monto", "categoria", "detalle"}:
                    gasto["tipo"] = inferir_tipo(gasto["categoria"], gasto["detalle"], gasto["monto"],
                                                 cfg["umbral_hormiga"])
                self.almacen.actualizar_gastos([gasto])
        if gasto:
            self._ultimo[persona] = id_gasto
            self._mostrar(para, "✏️ Corregido", gasto, cfg)
        else:
            self.wa.texto(para, "Ese gasto ya no está en la lista.")

    # --- Resumen ------------------------------------------------------------------------------------
    def _resumen(self, cfg: dict) -> str:
        hoy = self.hoy()
        mes = L.periodo_mes(hoy.year, hoy.month)
        df = L.filtrar(L.limpiar_gastos(self.almacen.leer_gastos()), mes)
        consumo = L.solo_consumo(df)
        if consumo.empty:
            return f"Todavía no hay gastos en {mes.etiqueta}."
        lineas = [f"📊 *{mes.etiqueta.capitalize()}:* S/ {consumo['monto'].sum():,.2f}", ""]
        lineas += [f"{f.categoria}: S/ {f.monto:,.2f}" for f in L.ranking_categorias(consumo).head(5).itertuples()]
        b = L.calcular_balance(df, cfg)
        lineas += ["", f"⚖️ {cfg['nombres'][b.deudor]} le debe S/ {b.monto:,.2f} a {cfg['nombres'][b.acreedor]}."
                   if b.deudor else "⚖️ Están a mano: nadie le debe a nadie."]
        return "\n".join(lineas)


def _sin_emoji(categoria: str) -> str:
    emoji, _, nombre = categoria.partition(" ")
    return nombre if nombre and not emoji.isalnum() else categoria
