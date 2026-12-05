import pytest

from assistant import pipeline
from assistant.settings import settings


@pytest.fixture(autouse=True)
def _isolated(tmp_path, monkeypatch):
    """No test writes to the real logs/, and no test inherits another test's sessions."""
    monkeypatch.setattr(settings, "unanswered_log_path", str(tmp_path / "unanswered.jsonl"))
    pipeline.SESSIONS.clear()
    yield
    pipeline.SESSIONS.clear()
