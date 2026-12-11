"""Convierte la clave JSON de la cuenta de servicio de Google en el texto de Secrets.

Uso:
    python scripts/json_a_secrets.py ruta/a/clave.json "https://docs.google.com/spreadsheets/d/.../edit"

Copia lo que imprime y pégalo en Streamlit Cloud → tu app → Settings → Secrets
(o guárdalo como .streamlit/secrets.toml para usar Google Sheets en tu PC).
"""

import json
import sys


def main() -> None:
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    ruta, hoja = sys.argv[1], sys.argv[2]
    with open(ruta, encoding="utf-8") as f:
        credenciales = json.load(f)
    if credenciales.get("type") != "service_account":
        sys.exit("Ese JSON no parece la clave de una cuenta de servicio (falta type = service_account).")
    # Un string JSON también es un string TOML válido (mismos escapes: \n, \", \\).
    lineas = ["[gsheets]", f"spreadsheet = {json.dumps(hoja)}", "", "[gcp_service_account]"]
    lineas += [f"{clave} = {json.dumps(valor)}" for clave, valor in credenciales.items()]
    print("\n".join(lineas))
    print(f"\n# Recuerda compartir la hoja (como Editor) con: {credenciales.get('client_email')}", file=sys.stderr)


if __name__ == "__main__":
    main()
