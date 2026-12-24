# Servidor del bot de WhatsApp (la app web no usa este archivo; vive en Streamlit Cloud).
FROM python:3.13-slim
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
COPY bot/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY finanzas ./finanzas
COPY bot ./bot
RUN useradd --no-create-home bot
USER bot
# Un solo proceso: la memoria de mensajes repetidos y el candado de la hoja viven en él.
CMD exec gunicorn "bot.servidor:desde_entorno()" --bind ":${PORT:-8080}" --workers 1 --threads 8 --timeout 120
