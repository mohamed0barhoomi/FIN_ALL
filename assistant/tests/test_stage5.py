"""Stage 5: the assistant listens on API_PORT (8765 by default; the platform's Django owns 8000), and /chat is an
alias of /assistant/chat with the same contract."""

import pytest
from fastapi.testclient import TestClient

from assistant.api import app
from assistant.settings import settings


@pytest.fixture
def client():
    return TestClient(app)


def test_default_port_is_not_the_platform_port():
    assert settings.api_port == 8765 and settings.api_port != 8000


def test_chat_alias_answers_like_the_main_route(client):
    a = client.post("/assistant/chat", json={"message": "bonjour", "session_id": "s5-a"}).json()
    b = client.post("/chat", json={"message": "bonjour", "session_id": "s5-b"}).json()
    assert set(a) == set(b) and a["reply_text"] == b["reply_text"] and b["lang"] == "fr"


def test_python_dash_m_assistant_uses_the_settings(monkeypatch):
    import runpy

    import uvicorn
    seen = {}
    monkeypatch.setattr(uvicorn, "run", lambda app, host, port: seen.update(app=app, host=host, port=port))
    runpy.run_module("assistant", run_name="__main__")
    assert seen == {"app": "assistant.api:app", "host": settings.api_host, "port": settings.api_port}
