"""check_providers.py --preflight: is the setup sound, without calling any model and without printing a secret."""

import httpx2
import pytest

import check_providers as cp
from assistant.finall import client
from assistant.settings import settings
from assistant.tests.test_capture_seed import run_capture


@pytest.fixture(autouse=True)
def _fresh(monkeypatch):
    monkeypatch.setattr(cp, "rows", [])
    monkeypatch.setattr(cp, "try_provider", lambda *a, **k: pytest.fail("preflight called a model"))
    monkeypatch.setattr(cp, "_port_state", lambda port: "free")
    monkeypatch.setattr(cp.sys, "argv", ["check_providers.py", "--preflight"])


def verdicts():
    return {layer: verdict for layer, verdict, _ in cp.rows}


def test_preflight_calls_no_model_and_reports_everything(capsys):
    run_capture(client.seed_dir())  # a captured seed: offline products exist
    code = cp.main()
    v = verdicts()
    for name in ("derja_lexicon", "tunisian_lexicon", "notion fiches", "platform", "offline products",
                 "offline agencies", "port 8000"):
        assert v[name] == cp.OK, (name, cp.rows)
    assert v["model layers"] == cp.SKIP  # tests have no key: template only, not a failure
    out = capsys.readouterr().out
    assert "no model was called" in out
    assert code == (1 if v[".env"] == cp.BAD else 0)


def test_no_offline_products_is_a_failure_with_the_fix(capsys):
    cp.main()
    rows = {layer: (verdict, detail) for layer, verdict, detail in cp.rows}
    assert rows["offline products"][0] == cp.BAD and "python capture_seed.py" in rows["offline products"][1]


def test_platform_down_is_a_failure(finall):
    finall.routes[("GET", "reference-values/")] = httpx2.ConnectError("refused", request=httpx2.Request("GET", "http://x/"))
    assert cp.main() == 1 and verdicts()["platform"] == cp.BAD


def test_a_missing_lexicon_is_a_failure(monkeypatch, tmp_path):
    monkeypatch.setattr(settings, "derja_lexicon_path", str(tmp_path / "nope.json"))
    assert cp.main() == 1 and verdicts()["derja_lexicon"] == cp.BAD


def test_port_taken_by_another_program_is_a_failure(monkeypatch):
    monkeypatch.setattr(cp, "_port_state", lambda port: "other")
    assert cp.main() == 1 and verdicts()["port 8000"] == cp.BAD


def test_no_secret_is_printed(monkeypatch, capsys):
    monkeypatch.setattr(settings, "groq_api_keys", "gsk_FAKE_preflight_secret_1")
    monkeypatch.setattr(settings, "groq_model", "some-model")
    monkeypatch.setattr(settings, "anthropic_api_key", "sk-ant-FAKE-preflight")
    cp.main()
    out = capsys.readouterr().out
    assert "FAKE" not in out and "groq (1 key(s))" in out
