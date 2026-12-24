"""Servidor web que recibe los avisos de Meta.

    gunicorn "bot.servidor:desde_entorno()"

Todo se configura con variables de entorno; la lista está en bot/README.md.
"""

from __future__ import annotations

import hmac
import json
import logging
import os
import re

import anthropic
from flask import Flask, Response, request

from bot.conversacion import Bot
from bot.whatsapp import WhatsApp, extraer_mensajes, firma_valida
from finanzas import constantes as C
from finanzas.almacenamiento import AlmacenamientoGoogleSheets

VARIABLES = ["WHATSAPP_TOKEN", "WHATSAPP_ID_TELEFONO", "WHATSAPP_SECRETO_APP", "WHATSAPP_CLAVE_VERIFICACION",
             "ANTHROPIC_API_KEY", "GOOGLE_CREDENCIALES", "GOOGLE_HOJA", "NUMERO_P1", "NUMERO_P2"]


def crear_app(bot: Bot, secreto_app: str, clave_verificacion: str) -> Flask:
    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 4 * 1024 * 1024  # los avisos de Meta pesan hasta 3 MB

    @app.get("/")
    def estado():
        return "El bot de Finanzas de casita está encendido."

    @app.get("/webhook")
    def verificar():
        """Meta lo llama una sola vez, al configurar la dirección del bot."""
        clave = request.args.get("hub.verify_token", "")
        if request.args.get("hub.mode") == "subscribe" and hmac.compare_digest(
                clave.encode(), clave_verificacion.encode()):
            return Response(request.args.get("hub.challenge", ""), mimetype="text/plain")
        return "Clave incorrecta", 403

    @app.post("/webhook")
    def recibir():
        if not firma_valida(request.get_data(), request.headers.get("X-Hub-Signature-256", ""), secreto_app):
            return "Firma incorrecta", 401
        # Se atiende antes de responder: Cloud Run frena el servidor en cuanto se responde. Si Meta
        # se impacienta y repite el aviso, el bot reconoce el mensaje y no lo anota dos veces.
        for mensaje in extraer_mensajes(request.get_json(force=True, silent=True) or {}):
            bot.atender(mensaje)
        return "ok"

    return app


def identificadores(valor: str) -> list[str]:
    """«987 654 321, PE.123» → ["51987654321", "PE.123"]: números de Perú o identificadores de Meta."""
    ids = []
    for parte in filter(None, (p.strip() for p in valor.split(","))):
        if re.fullmatch(r"[+\d\s()-]+", parte):
            numero = re.sub(r"\D", "", parte)
            ids.append(f"51{numero}" if len(numero) == 9 else numero)
        else:
            ids.append(parte)
    return ids


def desde_entorno() -> Flask:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    if faltan := [v for v in VARIABLES if not os.environ.get(v, "").strip()]:
        raise SystemExit(f"Faltan variables de entorno: {', '.join(faltan)}")
    env = {v: os.environ[v].strip() for v in VARIABLES}
    personas = {i: p for p, v in ((C.P1, "NUMERO_P1"), (C.P2, "NUMERO_P2")) for i in identificadores(env[v])}
    bot = Bot(
        AlmacenamientoGoogleSheets(json.loads(env["GOOGLE_CREDENCIALES"]), env["GOOGLE_HOJA"]),
        anthropic.Anthropic(api_key=env["ANTHROPIC_API_KEY"], timeout=60),
        WhatsApp(env["WHATSAPP_TOKEN"], env["WHATSAPP_ID_TELEFONO"]),
        personas,
    )
    return crear_app(bot, env["WHATSAPP_SECRETO_APP"], env["WHATSAPP_CLAVE_VERIFICACION"])
