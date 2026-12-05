import pytest

from assistant import pipeline
from assistant.metrics import METRICS
from assistant.settings import settings


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    """No test writes to the real logs/, no test inherits another test's sessions, and NO test reaches the
    network: FORCE_PROVIDER=template unless a test plugs in a fake provider itself. A filled GROQ_API_KEY in
    .env, or Groq having a bad night, can therefore never fail the build."""
    monkeypatch.setattr(settings, "unanswered_log_path", str(tmp_path / "unanswered.jsonl"))
    monkeypatch.setattr(settings, "usage_log_path", str(tmp_path / "usage.jsonl"))
    monkeypatch.setattr(settings, "force_provider", "template")
    pipeline.SESSIONS.clear()
    yield
    pipeline.SESSIONS.clear()


def pytest_terminal_summary(terminalreporter):
    """One line after the run: what the model step did (fake providers in tests, the real one in measure_groq)."""
    terminalreporter.write_line(METRICS.summary_line())
