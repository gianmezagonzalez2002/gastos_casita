# 🏡 Finanzas de casita

Aplicación web en Streamlit, pensada primero para el celular, para que una pareja en Lima
registre sus gastos (S/) en menos de 15 segundos y vea en qué se le va el dinero.

| Pestaña | Qué hace |
|---|---|
| ➕ **Registrar gasto** | Monto, categoría (una baldosa, un toque), quién pagó, tipo, detalle y fecha. Si no eliges la categoría o el tipo, se deducen del detalle (*Tottus* → supermercado; *Inca Kola* → hormiga). Muestra los últimos cinco movimientos y permite borrar cualquiera de ellos. |
| 📊 **Diagnóstico y *ranking*** | Mes y año, indicadores (total, promedio diario, categoría n.º 1), gasto por categoría, gastos fijos, variables y hormiga, evolución diaria con los fines de semana resaltados y el **detector de fugas** (gastos hormiga, restaurantes y *delivery* proyectados a doce meses). |
| ⚖️ **Balance de pareja** | Quién le debe cuánto a quién, con reparto 50/50 o proporcional al sueldo, y quién pagó cada categoría. |
| ⚙️ **Configuración y datos** | Nombres, ingresos, reparto, tasa de ahorro, enlaces personales para instalar la app, tabla editable completa y descarga en Excel o CSV. |

**Datos:** se guardan en Google Sheets si hay credenciales en `st.secrets`; si no, en un
archivo local `gastos.db` (SQLite). La primera vez se cargan quince gastos de ejemplo, que
se borran con un botón en *⚙️ Configuración y datos → Opciones avanzadas*.

**Categorías:** las nueve básicas más 🐾 Mascotas, 🧹 Limpieza/hogar y 🎁 Regalos/familia,
que salen del histórico `Inputs/gasto.xlsx` (las mascotas son cerca del 40 % del gasto). Las
palabras clave para reconocerlas están en [finanzas/categorias.py](finanzas/categorias.py).
En *Opciones avanzadas* se pueden ocultar categorías o crear otras.

## Usarla en tu computadora

```bash
uv sync
uv run streamlit run streamlit_app.py   # abre http://localhost:8501
uv run pytest                           # pruebas
```

## 🚀 Publicarla gratis e instalarla en los dos celulares

1. **Subir el código a GitHub.** `gastos.db`, `Inputs/` y las llaves `.json` están en
   `.gitignore`, así que no se suben.

2. **Crear la hoja y la llave de Google.**
   - En [Google Sheets](https://sheets.new) crea una hoja vacía y copia su dirección.
   - En [Google Cloud Console](https://console.cloud.google.com/) crea un proyecto, habilita
     **Google Sheets API**, crea una **cuenta de servicio** y descarga su llave en formato JSON.
   - Comparte la hoja con el correo de esa cuenta (`client_email` en el JSON) como **Editor**.

3. **Publicar en [share.streamlit.io](https://share.streamlit.io).** *Create app* → tu
   repositorio, la rama y el archivo `streamlit_app.py`. En **Advanced settings** elige
   Python 3.12 o una versión más reciente y, en **Secrets**, pega lo que muestra:
   ```bash
   python scripts/json_a_secrets.py llave.json "DIRECCIÓN_DE_TU_HOJA"
   ```
   (formato de referencia en [.streamlit/secrets.toml.example](.streamlit/secrets.toml.example)).
   En *Opciones avanzadas* debe decir **☁️ Conectado a Google Sheets**.

4. **Protegerla con un PIN.** Agrega esto al final de *Secrets*:
   ```toml
   [app]
   pin = "123456"
   clave_enlaces = "CLAVE_LARGA_AL_AZAR"
   ```
   `clave_enlaces` permite que los enlaces personales abran sin pedir el PIN. Debe tener 32
   caracteres o más; para crear una:
   ```bash
   python -c "import secrets; print(secrets.token_urlsafe(32))"
   ```
   El PIN admite 5 intentos fallidos cada 15 minutos y 20 al día, entre todos los visitantes.
   Si se bloquea, los enlaces personales siguen funcionando.

5. **Instalarla en cada celular.** En *⚙️ Configuración y datos → 📱 Instalar en cada
   celular* aparece un enlace personal para cada uno: con él, «¿Quién pagó?» viene marcado
   y no hay que escribir el PIN. Cada uno abre **su** enlace en su celular y:
   - **iPhone (Safari):** Compartir → **Agregar a pantalla de inicio**. Streamlit propone el
     nombre «Finanzas de casita · Streamlit»; bórrale « · Streamlit».
   - **Android (Chrome):** menú ⋮ → **Agregar a la pantalla principal** → **Crear acceso
     directo**. No elijas *Instalar*: abriría la dirección general, sin el enlace personal.

   Cada enlace funciona como una llave: no lo compartan. Si la app pasa un tiempo sin
   visitas, Streamlit Cloud la «duerme»; al abrirla, toca el botón para despertarla.

## Estructura

```
streamlit_app.py              interfaz: las cuatro pestañas
finanzas/constantes.py        categorías, tipos, colores y fecha de Lima (UTC-5)
finanzas/categorias.py        reconocimiento de categoría y tipo a partir del detalle
finanzas/logica.py            periodos, indicadores, fugas, balance y cambios de la tabla
finanzas/almacenamiento.py    Google Sheets (gspread) y SQLite con la misma interfaz
finanzas/graficos.py          gráficos de Plotly sin zoom ni barra de herramientas
finanzas/estilos.py           estilos para celular
finanzas/acceso.py            límite de intentos del PIN y clave de los enlaces
scripts/json_a_secrets.py     convierte la llave JSON de Google en el texto de Secrets
tests/                        pruebas (lógica y ambos almacenamientos; Sheets simulado)
```
