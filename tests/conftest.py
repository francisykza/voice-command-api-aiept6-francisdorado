import json
import os
from types import SimpleNamespace

# Clave falsa SOLO para pruebas: nunca se llama a Groq de verdad.
os.environ["GROQ_API_KEY"] = "test-key-not-real"
os.environ["ALLOWED_ORIGINS"] = "http://localhost:5173,http://127.0.0.1:5173"

import pytest
from fastapi.testclient import TestClient

from src.app.main import app
from src.app.services import groq_service, tasks_store


class FakeGroq:
    """Imita al cliente de Groq: devuelve respuestas preparadas y guarda las llamadas."""

    def __init__(self) -> None:
        self.answers: list[str] = []
        self.calls: list[dict] = []
        self.transcript = "texto transcrito"
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._chat))
        self.audio = SimpleNamespace(transcriptions=SimpleNamespace(create=self._transcribe))

    def will_answer(self, *answers) -> None:
        self.answers = [a if isinstance(a, str) else json.dumps(a) for a in answers]

    def _chat(self, **kwargs):
        self.calls.append(kwargs)
        content = self.answers.pop(0) if self.answers else "{}"
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])

    def _transcribe(self, **kwargs):
        self.calls.append(kwargs)
        return SimpleNamespace(text=self.transcript)


@pytest.fixture(autouse=True)
def clean_store():
    tasks_store.reset()
    yield
    tasks_store.reset()


@pytest.fixture
def fake_groq(monkeypatch) -> FakeGroq:
    fake = FakeGroq()
    monkeypatch.setattr(groq_service, "get_groq_client", lambda: fake)
    return fake


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)
