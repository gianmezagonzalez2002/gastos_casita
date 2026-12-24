"""Prueba el lector con una carpeta de boletas y capturas. No escribe en la hoja de gastos.

    uv run python scripts/leer_comprobantes.py                      # lee Inputs/comprobantes
    uv run python scripts/leer_comprobantes.py OTRA/CARPETA --modelos opus haiku

Por defecto usa la sesión de Claude Code de esta computadora (gasta del plan Pro, sin costo extra).
Con ``--motor api`` usa la API de Claude, que se paga aparte y es la que usará el bot.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from finanzas import constantes as C  # noqa: E402
from finanzas import lector  # noqa: E402

MODELOS = {"haiku": lector.MODELO, "opus": lector.MODELO_PRECISO}
EXTENSIONES = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}
SIMBOLOS = {lector.LISTO: "✅", lector.REVISAR: "❓", lector.DUPLICADO: "♻️ ", lector.PARECIDO: "👯",
            lector.DESCARTADO: "🚫"}


def buscar_claude() -> str:
    if ruta := shutil.which("claude"):
        return ruta
    patron = ".vscode-remote/extensions/anthropic.claude-code-*/resources/native-binary/claude"
    if rutas := sorted(Path.home().glob(patron), key=lambda r: r.stat().st_mtime):
        return str(rutas[-1])
    sys.exit("No encontré Claude Code en esta computadora. Usa --motor api.")


class ClientePro:
    """Imita al cliente de la API, pero pregunta a través de Claude Code (plan Pro)."""

    def __init__(self) -> None:
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._preguntar))
        self._programa = buscar_claude()

    def _preguntar(self, *, model: str, system: str, messages: list[dict], output_config: dict, **_) -> SimpleNamespace:
        # Sin la llave de la API en el entorno: si estuviera, Claude Code cobraría ahí y no en el plan.
        entorno = {k: v for k, v in os.environ.items() if k not in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")}
        with tempfile.TemporaryDirectory() as carpeta:
            proceso = subprocess.run(
                [self._programa, "-p", "--model", model, "--effort", output_config["effort"], "--tools", "",
                 "--strict-mcp-config", "--setting-sources", "", "--no-session-persistence",
                 "--system-prompt", system, "--json-schema", json.dumps(output_config["format"]["schema"]),
                 "--input-format", "stream-json", "--output-format", "stream-json", "--verbose"],
                input=json.dumps({"type": "user", "message": messages[0]}) + "\n",
                capture_output=True, text=True, timeout=180, cwd=carpeta, env=entorno,
            )
        eventos = [json.loads(linea) for linea in proceso.stdout.splitlines() if linea.startswith("{")]
        final = next((e for e in reversed(eventos) if e.get("type") == "result"), {})
        if final.get("is_error") or not final.get("structured_output"):
            raise lector.ErrorLectura(str(final.get("result") or proceso.stderr.strip() or "sin respuesta")[:200])
        texto = SimpleNamespace(type="text", text=json.dumps(final["structured_output"]))
        return SimpleNamespace(stop_reason="end_turn", content=[texto])


def main() -> None:
    analizador = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    analizador.add_argument("carpeta", nargs="?", type=Path, default=RAIZ / "Inputs" / "comprobantes")
    analizador.add_argument("--modelos", nargs="+", choices=MODELOS, default=["haiku"])
    analizador.add_argument("--motor", choices=["pro", "api"], default="pro")
    args = analizador.parse_args()

    archivos = sorted(a for a in args.carpeta.glob("*") if a.suffix.lower() in EXTENSIONES)
    if omitidos := [a.name for a in args.carpeta.glob("*") if a.is_file() and a not in archivos]:
        print("No leídos por su formato (conviértelos a JPG):", ", ".join(omitidos))
    if not archivos:
        sys.exit(f"No hay fotos ni PDF en {args.carpeta}")

    if args.motor == "pro":
        cliente = ClientePro()
    else:
        import anthropic

        cliente = anthropic.Anthropic()

    def intentar(par: tuple[str, Path]):
        try:
            return lector.leer(par[1].read_bytes(), cliente, MODELOS[par[0]])
        except lector.ErrorLectura as exc:
            return exc

    pares = [(modelo, archivo) for modelo in args.modelos for archivo in archivos]
    with ThreadPoolExecutor(max_workers=4) as grupo:
        respuestas = dict(zip(pares, grupo.map(intentar, pares)))

    for modelo in args.modelos:
        print(f"\n=== {modelo} ({MODELOS[modelo]}) ===")
        registrados: list[dict] = []
        for archivo in archivos:
            lecturas = respuestas[modelo, archivo]
            if isinstance(lecturas, Exception):
                print(f"⚠️  {archivo.name}: {lecturas}")
                continue
            if not lecturas:
                print(f"🚫 {archivo.name}: no es un comprobante de pago")
            for lectura in lecturas:
                r = lector.evaluar(lectura, C.P1, f"g{uuid.uuid4().hex[:11]}", registrados)
                if r.estado in (lector.LISTO, lector.REVISAR) and r.gasto:
                    registrados.append(r.gasto)
                g = r.gasto or {}
                resumen = " | ".join([g["fecha"], f"S/ {g['monto']:.2f}", g["categoria"],
                                      g["tipo"], g["detalle"]]) if g else f"{lectura.tipo}, {lectura.monto}"
                print(f"{SIMBOLOS[r.estado]} {archivo.name}: {resumen}")
                for motivo in r.motivos:
                    print(f"      ↳ {motivo}")


if __name__ == "__main__":
    main()
