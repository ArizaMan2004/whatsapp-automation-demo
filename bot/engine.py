"""Motor de auto-respuestas: FAQ, flujos guiados y derivación a un humano.

Sin dependencias externas. El estado de cada conversación vive en memoria,
indexado por el número de teléfono del cliente.
"""

from __future__ import annotations

import json
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path


def normalize(text: str) -> str:
    """Minúsculas, sin tildes y con espacios simples, para comparar palabras."""
    decomposed = unicodedata.normalize("NFKD", text or "")
    plain = "".join(c for c in decomposed if not unicodedata.combining(c))
    cleaned = "".join(c if c.isalnum() else " " for c in plain.lower())
    return " ".join(cleaned.split())


@dataclass
class Reply:
    text: str
    handoff: bool = False
    data: dict | None = None  # respuestas recogidas al terminar un flujo

    def to_dict(self) -> dict:
        out = {"reply": self.text, "handoff": self.handoff}
        if self.data is not None:
            out["data"] = self.data
        return out


@dataclass
class Session:
    flow: str | None = None
    step: int = 0
    answers: dict = field(default_factory=dict)
    with_human: bool = False


class Engine:
    def __init__(self, config: dict):
        self.config = config
        self.sessions: dict[str, Session] = {}
        self._handoff = [normalize(k) for k in config.get("handoff_keywords", [])]
        self._cancel = [normalize(k) for k in config.get("cancel_keywords", ["cancelar"])]

    @classmethod
    def from_file(cls, path: str | Path) -> "Engine":
        return cls(json.loads(Path(path).read_text(encoding="utf-8")))

    def session(self, user: str) -> Session:
        return self.sessions.setdefault(user, Session())

    def reset(self, user: str) -> None:
        self.sessions.pop(user, None)

    def handle(self, user: str, text: str) -> Reply:
        msg = normalize(text)
        s = self.session(user)

        # Mientras un humano atiende, el bot no responde.
        if s.with_human:
            return Reply("", handoff=True)

        if self._matches(msg, self._handoff):
            s.flow, s.step, s.answers, s.with_human = None, 0, {}, True
            return Reply(self.config["messages"]["handoff"], handoff=True)

        if s.flow:
            if self._matches(msg, self._cancel):
                s.flow, s.step, s.answers = None, 0, {}
                return Reply(self.config["messages"]["cancelled"])
            return self._continue_flow(s, text)

        for name, flow in self.config.get("flows", {}).items():
            if self._matches(msg, [normalize(t) for t in flow["triggers"]]):
                s.flow, s.step, s.answers = name, 0, {}
                return Reply(flow["steps"][0]["question"])

        faq = self._best_faq(msg)
        if faq:
            return Reply(faq["answer"])

        return Reply(self.config["messages"]["fallback"])

    def _continue_flow(self, s: Session, raw: str) -> Reply:
        flow = self.config["flows"][s.flow]
        step = flow["steps"][s.step]
        value = raw.strip()
        if step.get("type") == "number":
            try:
                value = int(value)
                if value <= 0:
                    raise ValueError
            except ValueError:
                return Reply(self.config["messages"]["invalid_number"])
        s.answers[step["key"]] = value
        s.step += 1
        if s.step < len(flow["steps"]):
            return Reply(flow["steps"][s.step]["question"])
        data = dict(s.answers)
        s.flow, s.step, s.answers = None, 0, {}
        return Reply(flow["done"].format(**data), data=data)

    def _best_faq(self, msg: str) -> dict | None:
        words = set(msg.split())
        best, best_score = None, 0
        for entry in self.config.get("faq", []):
            keys = [normalize(k) for k in entry["keywords"]]
            score = sum(1 for k in keys if (k in words if " " not in k else k in msg))
            if score > best_score:
                best, best_score = entry, score
        return best

    @staticmethod
    def _matches(msg: str, keywords: list[str]) -> bool:
        words = set(msg.split())
        return any((k in msg) if " " in k else (k in words) for k in keywords)
