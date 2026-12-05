import pytest

from assistant import pipeline
from assistant.finall import client as finall_client
from assistant.tests.finall_stub import FinallStub
from assistant.metrics import METRICS
from assistant.providers import keypool, status
from assistant.settings import settings


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    """No test writes to the real logs/, no test inherits another test's sessions, and NO test reaches the
    network: FORCE_PROVIDER=template unless a test plugs in a fake provider itself. A filled GROQ_API_KEY in
    .env, or Groq having a bad night, can therefore never fail the build."""
    monkeypatch.setattr(settings, "unanswered_log_path", str(tmp_path / "unanswered.jsonl"))
    monkeypatch.setattr(settings, "usage_log_path", str(tmp_path / "usage.jsonl"))
    monkeypatch.setattr(settings, "force_provider", "template")
    # The real keys in .env never reach a test: no key unless a test sets a fake one, no pitch key, no real waits,
    # and a pool client that refuses to be built unless a test plugs in a stubbed HTTP layer.
    monkeypatch.setattr(settings, "groq_api_keys", "")
    monkeypatch.setattr(settings, "groq_api_key", "")
    monkeypatch.setattr(settings, "groq_demo_key_index", "")
    monkeypatch.setattr(settings, "groq_wait_max_s", 0.0)
    monkeypatch.setattr(keypool, "_make_client", _no_network_client)
    monkeypatch.setattr(keypool, "_host_resolves", lambda host, timeout: True)  # no test resolves a name
    # No local model, no Claude, test mode, and no /health probe leaves the machine.
    monkeypatch.setattr(settings, "ollama_model", "")
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    monkeypatch.setattr(settings, "llm_mode", "test")
    monkeypatch.setattr(settings, "secure_mode", False)
    monkeypatch.setattr(status, "http_probe", _no_network_probe)
    # The FinAll platform API: never the real one (no Django needed), never the real snapshot in data/cache/.
    monkeypatch.setattr(settings, "finall_prefetch", False)
    monkeypatch.setattr(settings, "finall_cache_dir", str(tmp_path / "finall_cache"))
    monkeypatch.setattr(settings, "finall_seed_dir", str(tmp_path / "finall_seed"))  # never the committed seed
    monkeypatch.setattr(settings, "finall_api_base", "http://finall.test/api/tools/")
    monkeypatch.setattr(finall_client, "STATE", finall_client._State())
    # Every test talks to a stand-in that answers with the contract's REAL captured responses (no Django needed);
    # the `finall` fixture hands it to a test that wants to change a route or read the requests sent.
    stub = FinallStub()
    monkeypatch.setattr(finall_client, "_make_client", stub.factory)
    _STUB["current"] = stub
    keypool.reset_pool()
    pipeline.SESSIONS.clear()
    yield
    pipeline.SESSIONS.clear()
    keypool.reset_pool()


def _no_network_probe(url):
    return False, None  # /health in tests: nothing is reachable, and nothing leaves the machine


_STUB: dict = {}


@pytest.fixture
def finall():
    """The FinAll API stand-in of this test (assistant/tests/finall_stub.py)."""
    return _STUB["current"]


def _no_network_client(api_key, base_url):
    raise AssertionError("a test tried to build a real Groq client")


def pytest_terminal_summary(terminalreporter):
    """One line after the run: what the model step did (fake providers in tests, the real one in measure_groq)."""
    terminalreporter.write_line(METRICS.summary_line())
