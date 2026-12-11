# 💑 Finanzas en Pareja

App web *mobile-first* en Streamlit para que una pareja en Lima registre sus gastos (S/)
en menos de 15 segundos desde el celular y vea en qué se les va la plata.

| Pestaña | Qué hace |
|---|---|
| ➕ **Registrar Gasto** | Monto, categoría (una baldosa, un toque), quién pagó, tipo, detalle y fecha. Si no eliges categoría o tipo, se deducen del detalle (*"Tottus"* → Supermercado, *"Inca Kola"* → Hormiga). Muestra los últimos 5 movimientos y permite borrar el último. |
| 📊 **Diagnóstico y Ranking** | Mes/año, KPIs (total, promedio diario, categoría #1), ranking de categorías, dona Fijo/Variable/Hormiga, evolución diaria con fines de semana resaltados y el **detector de fugas** (Hormiga + Restaurantes proyectado a 12 meses). |
| ⚖️ **Balance de Pareja** | Quién le debe cuánto a quién, en modo 50/50 o proporcional al sueldo, más quién pagó cada categoría. |
| ⚙️ **Configuración y Datos** | Nombres, ingresos, reparto, tasa de ahorro, «este celular es de…», tabla editable completa y descarga a Excel/CSV. |

**Datos:** Google Sheets si hay credenciales en `st.secrets`; si no, un archivo local
`gastos.db` (SQLite). La primera vez se cargan 15 gastos de ejemplo de Lima, que se
borran con un botón en *⚙️ → Opciones avanzadas*.

**Categorías:** las 9 base + 🐾 Mascotas, 🧹 Limpieza/Hogar y 🎁 Regalos/Familia, que
salen de `Inputs/gasto.xlsx` (las mascotas son ~40% del gasto histórico). Las palabras
clave para autodetectarlas están en [finanzas/categorias.py](finanzas/categorias.py). En
*Opciones avanzadas* puedes ocultar categorías o crear nuevas.

## Correrla en tu PC

```bash
uv sync
uv run streamlit run streamlit_app.py   # abre http://localhost:8501
uv run pytest                           # pruebas
```

## 🚀 Publicarla gratis e instalarla en ambos celulares (≈5 minutos)

1. **Sube el código a GitHub.** Crea un repositorio (puede ser privado) y haz `git push`.
   `gastos.db`, `Inputs/` y las claves `.json` están en `.gitignore`, así que no se suben.

2. **Crea la hoja y la "llave" de Google.**
   - En [Google Sheets](https://sheets.new) crea una hoja vacía (ej. *Gastos casita*) y copia su URL.
   - En [Google Cloud Console](https://console.cloud.google.com/): crea un proyecto →
     *APIs y servicios → Biblioteca* → habilita **Google Sheets API** →
     *IAM → Cuentas de servicio* → **Crear cuenta de servicio** → en ella, *Claves →
     Agregar clave → JSON* (se descarga un archivo).
   - En la hoja, **Compartir** con el `client_email` de ese JSON como **Editor**.

3. **Despliega en [share.streamlit.io](https://share.streamlit.io).** *Create app* →
   elige tu repo, rama `main` y archivo `streamlit_app.py`. En **Advanced settings**
   elige Python 3.12 o superior y, en **Secrets**, pega lo que imprime:
   ```bash
   python scripts/json_a_secrets.py clave.json "URL_DE_TU_HOJA"
   ```
   (formato de referencia: [.streamlit/secrets.toml.example](.streamlit/secrets.toml.example)).
   Toca **Deploy**: la app crea sola las pestañas `gastos` y `config` en la hoja. En
   *⚙️ → Opciones avanzadas* debe decir **☁️ Conectado a Google Sheets**.

4. **Hazla privada.** En la app: *Share* → *Only specific people can view this app* e
   invita el correo de tu pareja. Si prefieres dejarla pública, agrega un PIN en Secrets:
   ```toml
   [app]
   pin = "2580"
   ```

5. **Instálala como app (PWA) en cada celular.** Abre la URL, entra a
   *⚙️ Configuración → Este celular es de…* y elige tu nombre (la URL queda con
   `?yo=1` o `?yo=2`, así «¿Quién pagó?» vendrá marcado). Luego:
   - **iPhone (Safari):** botón Compartir → **Agregar a pantalla de inicio**.
   - **Android (Chrome):** menú ⋮ → **Agregar a la pantalla principal** / **Instalar app**.

   Si la app pasa un tiempo sin visitas, Streamlit Cloud la "duerme": al abrirla toca el
   botón para despertarla y espera unos segundos.

## Estructura

```
streamlit_app.py              UI: las 4 pestañas
finanzas/constantes.py        categorías, tipos, colores, fecha de Lima (UTC-5)
finanzas/categorias.py        autodetección de categoría/tipo (reglas del Excel + marcas de Lima)
finanzas/logica.py            periodos, KPIs, fugas, balance, diferencias de la tabla
finanzas/almacenamiento.py    Google Sheets (gspread) y SQLite con la misma interfaz
finanzas/graficos.py          gráficos Plotly sin zoom ni barra (no atrapan el scroll)
finanzas/estilos.py           CSS mobile-first
scripts/json_a_secrets.py     clave JSON de Google → texto para Secrets
tests/                        pytest (lógica + ambos backends, Sheets simulado)
```
