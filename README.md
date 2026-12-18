# WhatsApp Automation Demo

Motor de auto-respuestas para WhatsApp: preguntas frecuentes, flujos guiados, derivación a un humano y webhook HTTP. Python sin dependencias, 9 tests.

El ejemplo está configurado para una imprenta, pero todo el comportamiento sale de [`bot/config.json`](bot/config.json): cambiar de negocio es editar ese archivo, no el código.

## Qué hace

- **Preguntas frecuentes**: responde por palabras clave, sin importar tildes, mayúsculas ni signos ("¿Dónde quedan?" = "donde quedan").
- **Flujos guiados**: por ejemplo, una cotización que pregunta producto, cantidad y nombre, valida que la cantidad sea un número y devuelve los datos recogidos en `data`.
- **Derivación a un humano**: al escribir "asesor" el bot se calla para ese cliente hasta que el negocio lo libera con `POST /release`.
- **Conversaciones independientes**: cada número de teléfono tiene su propio estado.
- **Webhook protegido**: si defines `WEBHOOK_TOKEN`, cada petición debe traer la cabecera `X-Webhook-Token`.

## Uso

Requiere Python 3.10 o superior.

```bash
python -m unittest -v          # 9 tests
python -m bot.server           # http://127.0.0.1:8080
```

Variables opcionales: `PORT`, `BOT_CONFIG` (ruta a otro config) y `WEBHOOK_TOKEN`.

```bash
curl -X POST http://127.0.0.1:8080/webhook \
  -H "Content-Type: application/json" \
  -d '{"from": "+580000000001", "text": "quiero cotizar"}'
# {"reply": "¿Qué producto necesitas? ...", "handoff": false}
```

| Ruta | Cuerpo | Respuesta |
|---|---|---|
| `POST /webhook` | `{"from": "...", "text": "..."}` | `{"reply", "handoff", "data"?}` |
| `POST /release` | `{"from": "..."}` | `{"ok": true}`: el bot vuelve a atender a ese cliente |
| `GET /health` | | `{"ok": true}` |

## Conectarlo a WhatsApp

El servidor recibe y responde JSON simple, así que se conecta detrás de cualquier proveedor (WhatsApp Cloud API, Twilio, n8n): el proveedor recibe el mensaje, llama a `/webhook` y envía `reply` al cliente. Si `handoff` es `true`, se notifica al equipo en lugar de responder.

## Estructura

```
bot/engine.py    motor: normalización, FAQ, flujos y derivación
bot/server.py    servidor HTTP del webhook (librería estándar)
bot/config.json  contenido del negocio
tests/           9 tests (motor y webhook)
```

El estado vive en memoria: es una demo. En producción se guardaría en Redis o en una base de datos.
