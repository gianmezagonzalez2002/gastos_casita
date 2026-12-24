# 🤖 Bot de WhatsApp de Finanzas de casita

Recibe fotos de boletas, capturas de Yape o mensajes como «almuerzo 25» y los anota en la misma hoja de Google que usa la app.

```
WhatsApp ─► Meta ─► bot (Google Cloud Run) ─► Claude Haiku 5.5 (lee la foto)
                                          └─► Google Sheets ◄─ app web (Streamlit)
```

## Qué hace con cada mensaje

| Mandas | Responde |
|---|---|
| Foto, captura o PDF claros | ✅ Lo anota y ofrece «Cambiar categoría» y «Borrar» |
| Algo sin fecha o sin categoría | ✅ Lo anota igual y dice qué falta |
| La boleta y el yape de la misma compra | ❓ Pregunta si es otro gasto o el mismo |
| Un comprobante ya registrado | ♻️ No lo repite |
| Un yape recibido o un monto en dólares | 🚫 No lo anota y explica por qué |
| «almuerzo 25», «taxi 12.50 ayer» | ✅ Lo anota |
| «era restaurante», «fueron 45», «lo pagó mi pareja» | ✏️ Corrige el último gasto, o el del mensaje que respondes |
| «borrar» | 🗑️ Quita el último y ofrece «Deshacer» |
| «resumen» | 📊 Total del mes y balance |

Quién pagó sale del número que escribe. Si la nota de la foto dice «compartida», va a la cuenta compartida.

## Variables de entorno

| Variable | De dónde sale |
|---|---|
| `WHATSAPP_TOKEN` | Meta: token de un usuario del sistema |
| `WHATSAPP_ID_TELEFONO` | Meta: *Phone number ID* (no es el número) |
| `WHATSAPP_SECRETO_APP` | Meta: Configuración de la app → Básica → Clave secreta |
| `WHATSAPP_CLAVE_VERIFICACION` | La inventan ustedes; se escribe igual en Meta |
| `ANTHROPIC_API_KEY` | platform.claude.com → API keys |
| `GOOGLE_CREDENCIALES` | El contenido completo del archivo JSON de la cuenta de servicio |
| `GOOGLE_HOJA` | La dirección de la hoja de cálculo |
| `NUMERO_P1`, `NUMERO_P2` | El celular de cada uno. Admite varios separados por comas |

Si alguien activa un nombre de usuario en WhatsApp, Meta puede dejar de enviar su número. En ese caso, el registro del bot muestra un identificador como `PE.1234…`: agréguenlo a su variable, separado por una coma.

## Publicación

El `Dockerfile` de la raíz arma el servidor. En Cloud Run debe tener **una instancia como máximo** (`--max-instances 1`) y permitir el acceso sin autenticación, porque Meta llama al bot sin una cuenta de Google. El bot rechaza todo aviso que no venga firmado por Meta y no responde a otros números.

En Meta, la dirección del *webhook* es la de Cloud Run terminada en `/webhook`, suscrita al campo `messages`.

## Pruebas

```bash
uv run --group bot pytest                              # sin red ni costo
uv run --group bot python scripts/leer_comprobantes.py # lee las fotos de Inputs/comprobantes
```
