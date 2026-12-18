import json
import threading
import unittest
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer
from pathlib import Path

from bot.engine import Engine, normalize
from bot.server import make_handler

CONFIG = Path(__file__).resolve().parent.parent / "bot" / "config.json"
USER = "+580000000001"


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.engine = Engine.from_file(CONFIG)

    def test_normalize_removes_accents_and_punctuation(self):
        self.assertEqual(normalize("  ¿Cuál es la DIRECCIÓN?? "), "cual es la direccion")

    def test_faq_answers_without_accents(self):
        reply = self.engine.handle(USER, "¿Dónde quedan? necesito la ubicación")
        self.assertIn("Av. Principal", reply.text)
        self.assertFalse(reply.handoff)

    def test_unknown_message_gets_fallback(self):
        reply = self.engine.handle(USER, "asdf qwerty")
        self.assertIn("No entendí", reply.text)

    def test_quote_flow_collects_all_answers(self):
        self.assertIn("producto", self.engine.handle(USER, "Quiero cotizar").text)
        self.assertIn("unidades", self.engine.handle(USER, "volantes").text)
        self.assertIn("nombre", self.engine.handle(USER, "500").text)
        reply = self.engine.handle(USER, "María")
        self.assertEqual(reply.data, {"producto": "volantes", "cantidad": 500, "nombre": "María"})
        self.assertIn("500 x volantes", reply.text)
        self.assertIsNone(self.engine.session(USER).flow)

    def test_flow_rejects_invalid_number_and_keeps_step(self):
        self.engine.handle(USER, "cotizar")
        self.engine.handle(USER, "tarjetas")
        self.assertIn("número entero", self.engine.handle(USER, "muchas").text)
        self.assertIn("nombre", self.engine.handle(USER, "100").text)

    def test_cancel_leaves_flow(self):
        self.engine.handle(USER, "cotizar")
        self.assertIn("cancelé", self.engine.handle(USER, "cancelar").text)
        self.assertIn("Atendemos", self.engine.handle(USER, "horario").text)

    def test_handoff_silences_bot_until_released(self):
        reply = self.engine.handle(USER, "quiero hablar con un asesor")
        self.assertTrue(reply.handoff)
        silent = self.engine.handle(USER, "horario")
        self.assertEqual((silent.text, silent.handoff), ("", True))
        self.engine.reset(USER)
        self.assertIn("Atendemos", self.engine.handle(USER, "horario").text)

    def test_sessions_are_isolated_per_user(self):
        self.engine.handle(USER, "cotizar")
        other = self.engine.handle("+580000000002", "horario")
        self.assertIn("Atendemos", other.text)
        self.assertEqual(self.engine.session(USER).flow, "cotizacion")


class WebhookTests(unittest.TestCase):
    def test_webhook_requires_token_and_answers_json(self):
        engine = Engine.from_file(CONFIG)
        server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(engine, "secreto"))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_address[1]}/webhook"
        body = json.dumps({"from": USER, "text": "horario"}).encode()

        def post(token):
            req = urllib.request.Request(url, data=body, method="POST",
                                         headers={"Content-Type": "application/json", "X-Webhook-Token": token})
            return urllib.request.urlopen(req, timeout=5)

        try:
            with self.assertRaises(urllib.error.HTTPError) as err:
                post("incorrecto")
            self.assertEqual(err.exception.code, 401)
            err.exception.close()
            with post("secreto") as resp:
                data = json.loads(resp.read().decode("utf-8"))
            self.assertIn("Atendemos", data["reply"])
            self.assertFalse(data["handoff"])
        finally:
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
