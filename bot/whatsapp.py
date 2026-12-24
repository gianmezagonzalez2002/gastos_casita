"""Conexión con la API de WhatsApp de Meta: recibir, responder y descargar fotos."""

from __future__ import annotations

import hashlib
import hmac
import logging
from dataclasses import dataclass

import requests

log = logging.getLogger("bot.whatsapp")

VERSION_API = "v27.0"
TAMANO_MAXIMO = 20 * 1024 * 1024  # bytes; una boleta en PDF o una foto pesan mucho menos

# Límites de Meta para los mensajes con botones y listas.
MAX_CUERPO, MAX_BOTONES, MAX_FILAS, MAX_TITULO_BOTON, MAX_TITULO_FILA = 1024, 3, 10, 20, 24
MAX_ID_BOTON, MAX_ID_FILA = 256, 200


@dataclass(frozen=True)
class Mensaje:
    id: str
    remitente: str  # número con código de país, o el identificador de Meta si no llega el número
    tipo: str  # texto | archivo | boton | otro
    texto: str = ""  # lo escrito, o la nota que acompaña a una foto
    archivo: str = ""  # id del archivo en Meta
    boton: str = ""  # id del botón o de la fila que tocó
    cita: str = ""  # id del mensaje al que responde


def firma_valida(cuerpo: bytes, cabecera: str, secreto: str) -> bool:
    """Comprueba que el aviso viene de Meta (cabecera X-Hub-Signature-256)."""
    esperada = "sha256=" + hmac.new(secreto.encode(), cuerpo, hashlib.sha256).hexdigest()
    return hmac.compare_digest(esperada.encode(), (cabecera or "").encode())


def _mensaje(m: dict) -> Mensaje:
    # Desde 2026 Meta puede omitir el número de quien usa nombre de usuario; llega «from_user_id».
    base = {"id": m["id"], "remitente": m.get("from") or m.get("from_user_id") or "",
            "cita": (m.get("context") or {}).get("id") or ""}
    tipo = m.get("type")
    if tipo == "text":
        return Mensaje(**base, tipo="texto", texto=m["text"]["body"].strip())
    if tipo in ("image", "document"):
        return Mensaje(**base, tipo="archivo", archivo=m[tipo]["id"], texto=(m[tipo].get("caption") or "").strip())
    if tipo == "interactive":
        respuesta = m["interactive"]
        return Mensaje(**base, tipo="boton", boton=respuesta[respuesta["type"]]["id"])
    return Mensaje(**base, tipo="reaccion" if tipo in ("reaction", "system", "unsupported") else "otro")


def extraer_mensajes(aviso: dict) -> list[Mensaje]:
    """Saca los mensajes de un aviso de Meta; ignora los de «entregado», «leído», etc."""
    mensajes = []
    for entrada in aviso.get("entry") or []:
        for cambio in entrada.get("changes") or []:
            for m in (cambio.get("value") or {}).get("messages") or []:
                try:
                    mensajes.append(_mensaje(m))
                except (KeyError, TypeError, AttributeError):
                    log.warning("Mensaje con un formato que no conozco (tipo %s)", m.get("type"))
    return mensajes


class WhatsApp:
    """Envía mensajes. Si un envío falla lo registra y sigue: el gasto ya quedó anotado."""

    def __init__(self, token: str, id_telefono: str, base: str = "https://graph.facebook.com"):
        self._base, self._telefono = f"{base}/{VERSION_API}", id_telefono
        self._cabeceras = {"Authorization": f"Bearer {token}"}

    def _enviar(self, cuerpo: dict) -> str | None:
        """Devuelve el id del mensaje enviado, o None si falló."""
        try:
            r = requests.post(f"{self._base}/{self._telefono}/messages", headers=self._cabeceras, timeout=20,
                              json={"messaging_product": "whatsapp", **cuerpo})
        except requests.RequestException as exc:
            log.error("No se pudo enviar a WhatsApp: %s", type(exc).__name__)
            return None
        if not r.ok:
            log.error("WhatsApp rechazó un envío (%s): %s", r.status_code, r.text[:300])
            return None
        return ((r.json().get("messages") or [{}])[0]).get("id")

    @staticmethod
    def _destino(persona: str) -> dict:
        return {"to": persona} if persona.isdigit() else {"recipient": persona}

    def escribiendo(self, id_mensaje: str) -> None:
        """Marca el mensaje como leído y muestra «escribiendo…» mientras se lee la foto."""
        self._enviar({"status": "read", "message_id": id_mensaje, "typing_indicator": {"type": "text"}})

    def texto(self, para: str, cuerpo: str) -> str | None:
        return self._enviar({**self._destino(para), "type": "text", "text": {"body": cuerpo[:4000]}})

    def botones(self, para: str, cuerpo: str, botones: list[tuple[str, str]]) -> str | None:
        """``botones``: pares (id, título)."""
        return self._enviar({**self._destino(para), "type": "interactive", "interactive": {
            "type": "button", "body": {"text": cuerpo[:MAX_CUERPO]},
            "action": {"buttons": [{"type": "reply", "reply": {"id": i, "title": t[:MAX_TITULO_BOTON]}}
                                   for i, t in botones[:MAX_BOTONES]]},
        }})

    def lista(self, para: str, cuerpo: str, boton: str, filas: list[tuple[str, str]]) -> str | None:
        return self._enviar({**self._destino(para), "type": "interactive", "interactive": {
            "type": "list", "body": {"text": cuerpo[:MAX_CUERPO]},
            "action": {"button": boton[:MAX_TITULO_BOTON], "sections": [{
                "title": "Opciones", "rows": [{"id": i, "title": t[:MAX_TITULO_FILA]} for i, t in filas[:MAX_FILAS]],
            }]},
        }})

    def descargar(self, id_archivo: str) -> bytes:
        ficha = requests.get(f"{self._base}/{id_archivo}", headers=self._cabeceras, timeout=20)
        ficha.raise_for_status()
        datos = ficha.json()
        if int(datos.get("file_size") or 0) > TAMANO_MAXIMO:
            raise ValueError("archivo demasiado grande")
        archivo = requests.get(datos["url"], headers=self._cabeceras, timeout=60)
        archivo.raise_for_status()
        return archivo.content
