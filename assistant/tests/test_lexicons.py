"""The two lexicons: a missing or empty one degrades (the bot still answers) and is VISIBLE (ERROR log with the
resolved path, /health names the degraded component). And both files are tracked by git, so a clone has them."""

import json
import logging
import shutil
import subprocess

import pytest
from fastapi.testclient import TestClient

from assistant import lexicons
from assistant.api import app
from assistant.lang import derja, tunisian_lexicon
from assistant.settings import PROJECT_ROOT, settings

LEXICON_FILES = ("data/derja_lexicon.json", "data/tunisian_lexicon.json")


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    monkeypatch.setattr(lexicons, "_LAST", None)


@pytest.fixture
def no_derja(monkeypatch, tmp_path):
    missing = tmp_path / "derja_lexicon.json"
    monkeypatch.setattr(settings, "derja_lexicon_path", str(missing))
    # derja.py caches its tables in module globals: start empty, restored after the test.
    for name in ("_LEXICON_CACHE", "_PHRASE_PATTERNS", "_ARABIC_PHRASE_KEYS"):
        monkeypatch.setattr(derja, name, None if name == "_LEXICON_CACHE" else getattr(derja, name))
    return missing


@pytest.fixture
def no_tunisian(monkeypatch, tmp_path):
    missing = tmp_path / "tunisian_lexicon.json"
    monkeypatch.setattr(settings, "tunisian_lexicon_path", str(missing))
    monkeypatch.setattr(tunisian_lexicon, "PATH", missing)  # read at import time in that module
    tunisian_lexicon._index.cache_clear()
    yield missing
    tunisian_lexicon._index.cache_clear()


def _run(caplog, name, missing, reason="file missing"):
    caplog.set_level(logging.ERROR, logger="assistant.lexicons")
    with TestClient(app) as c:  # runs the lifespan: the startup check
        for message in ("aslema, n7eb ta2min sa77a", "شنوة الكريدي؟", "Bonjour"):
            r = c.post("/assistant/chat", json={"message": message})
            assert r.status_code == 200 and r.json()["reply_text"].strip(), message  # still answers
        h = c.get("/health").json()
    errors = [r.getMessage() for r in caplog.records if r.name == "assistant.lexicons" and r.levelno == logging.ERROR]
    assert any(name in m and reason in m and str(missing) in m for m in errors), errors
    assert h["status"] == "degraded" and h["degraded"] == [name]
    comp = h["components"]["lexicons"][name]
    assert comp["status"] == "degraded" and comp["reason"] == reason and comp["path"] == str(missing)
    other = next(k for k in h["components"]["lexicons"] if k != name)
    assert h["components"]["lexicons"][other]["status"] == "ok"


def test_missing_derja_lexicon_degrades_loudly(caplog, no_derja):
    _run(caplog, "derja_lexicon", no_derja)


def test_missing_tunisian_lexicon_degrades_loudly(caplog, no_tunisian):
    _run(caplog, "tunisian_lexicon", no_tunisian)


def test_an_empty_lexicon_is_degraded_too(caplog, no_tunisian):
    no_tunisian.write_text(json.dumps({"schema_version": 1, "entries": []}), encoding="utf-8")
    _run(caplog, "tunisian_lexicon", no_tunisian, reason="zero entries")


def test_an_unparseable_lexicon_is_degraded_too(caplog, no_derja):
    no_derja.write_text("{ not json", encoding="utf-8")
    _run(caplog, "derja_lexicon", no_derja, reason="unreadable: JSONDecodeError")


def test_both_lexicons_present_means_ok():
    with TestClient(app) as c:
        h = c.get("/health").json()
    assert h["status"] == "ok" and h["degraded"] == []
    for name, comp in h["components"]["lexicons"].items():
        assert comp["status"] == "ok" and comp["entries"] > 0, name


def test_both_lexicon_files_are_tracked_by_git():
    if shutil.which("git") is None:
        pytest.skip("git not installed")
    out = subprocess.run(["git", "ls-files", "--error-unmatch", *LEXICON_FILES], cwd=PROJECT_ROOT,
                         capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    assert sorted(out.stdout.split()) == sorted(LEXICON_FILES)
