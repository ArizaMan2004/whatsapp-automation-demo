"""Servidor HTTP del webhook (solo librería estándar).

POST /webhook   {"from": "+58...", "text": "hola"}  -> {"reply": "...", "handoff": false}
POST /release   {"from": "+58..."}                   -> devuelve la conversación al bot
GET  /health                                          -> {"ok": true}

Si la variable de entorno WEBHOOK_TOKEN está definida, cada POST debe traer
la cabecera X-Webhook-Token con ese valor.
"""

from __future__ import annotations

import hmac
import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from bot.engine import Engine

MAX_BODY = 64 * 1024


def make_handler(engine: Engine, token: str | None):
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, payload: dict) -> None:
            body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _read_json(self) -> dict | None:
            length = int(self.headers.get("Content-Length") or 0)
            if length <= 0 or length > MAX_BODY:
                return None
            try:
                data = json.loads(self.rfile.read(length).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                return None
            return data if isinstance(data, dict) else None

        def do_GET(self):
            if self.path == "/health":
                return self._send(200, {"ok": True})
            self._send(404, {"error": "not found"})

        def do_POST(self):
            if token and not hmac.compare_digest(self.headers.get("X-Webhook-Token", ""), token):
                return self._send(401, {"error": "unauthorized"})
            data = self._read_json()
            if data is None:
                return self._send(400, {"error": "El cuerpo debe ser un objeto JSON en UTF-8"})
            if not isinstance(data.get("from"), str) or not data["from"]:
                return self._send(400, {"error": "JSON inválido: falta 'from'"})
            if self.path == "/webhook":
                if not isinstance(data.get("text"), str):
                    return self._send(400, {"error": "JSON inválido: falta 'text'"})
                return self._send(200, engine.handle(data["from"], data["text"]).to_dict())
            if self.path == "/release":
                engine.reset(data["from"])
                return self._send(200, {"ok": True})
            self._send(404, {"error": "not found"})

        def log_message(self, fmt, *args):  # registro corto en stderr
            sys.stderr.write("%s %s\n" % (self.command, self.path))

    return Handler


def main() -> None:
    config = Path(os.environ.get("BOT_CONFIG", Path(__file__).with_name("config.json")))
    port = int(os.environ.get("PORT", "8080"))
    engine = Engine.from_file(config)
    server = ThreadingHTTPServer(("127.0.0.1", port), make_handler(engine, os.environ.get("WEBHOOK_TOKEN")))
    print(f"Bot escuchando en http://127.0.0.1:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
