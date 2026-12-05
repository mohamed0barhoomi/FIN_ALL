"""Explain-verbs, keyword normalisation, and the model-assisted routing fallback. All offline: stub providers."""

import json

import pytest
from fastapi.testclient import TestClient

from assistant import fallback, pipeline
from assistant.api import app
from assistant.knowledge import discovery
from assistant.metrics import METRICS
from assistant.providers import template
from assistant.providers.base import Completion, ProviderError
from assistant.settings import settings

NEVER_UNDERSTOOD = ("Ma fhemtekch", "ما فهمتكش", "pas bien compris", "did not quite understand")
UNREADABLE = "nheb nfhem el 7keya hedhi"  # arabizi; the code cannot classify it


class Router:
    """A stub routing model: returns `answer` (dict -> JSON, or an exception), records what it was sent."""

    model = "stub-router"

    def __init__(self, answer, name="groq"):
        self.answer, self.name = answer, name
        self.calls = []

    def complete(self, system, user, timeout, schema=None):
        self.calls.append({"user": json.loads(user), "schema": schema, "timeout": timeout})
        if isinstance(self.answer, Exception):
            raise self.answer
        text = self.answer if isinstance(self.answer, str) else json.dumps(self.answer, ensure_ascii=False)
        return Completion(text=text, prompt_tokens=50, completion_tokens=20)


def answer(intent, notion_id=None, categorie=None, question=None):
    return {"intent": intent, "notion_id": notion_id, "categorie": categorie, "question": question}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "show_fictitious", True)
    return TestClient(app)


@pytest.fixture
def router(monkeypatch):
    """Plug a stub as the fallback's provider (the reply chain stays the template: FORCE_PROVIDER=template)."""
    def _plug(ans, name="groq"):
        r = Router(ans, name)
        monkeypatch.setattr(pipeline, "_fallback_provider", lambda secure: r)
        return r
    return _plug


def say(client, message, sid=None, **extra):
    r = client.post("/assistant/chat", json={"message": message, "session_id": sid, **extra})
    assert r.status_code == 200, r.text
    return r.json()


# ------------------------------------------------------------------ 1. explain-verbs (code only)

@pytest.mark.parametrize("message, notion", [
    ("nheb na3ref hajet 3ala les micro credits", "NOT-001"),  # live run: was "9addeh t7eb tetsallef?"
    ("fasarli tawa les micro_assurances", "NOT-002"),          # live run: was "Ma fhemtekch mli7"
    ("nheb na3ref 3la el kridi b 3000 dinar", "NOT-001"),     # an amount later in the sentence: still a notion
    ("explique-moi le microcrédit", "NOT-001"),
    ("je veux savoir ce qu'est une prime d'assurance", "NOT-002"),
    ("tell me about loans", "NOT-001"),
    ("نحب نعرف شنوة الكريدي", "NOT-001"),
])
def test_explain_verb_with_a_product_word_is_a_notion(client, message, notion):
    body = say(client, message)
    assert body["notion_ids"] == [notion] and body["offer_ids"] == []


@pytest.mark.parametrize("message", ["fasarli tawa les micro_assurances", "chnowa les micro credits"])
def test_arabizi_explain_verb_is_answered_in_arabizi(client, message):
    body = say(client, message)
    assert (body["lang"], body["script"]) == ("tn", "arabizi") and body["notion_ids"]


def test_a_need_without_an_explain_verb_is_still_a_need(client):
    assert "9addeh" in say(client, "n7eb kridi")["reply_text"]


# ------------------------------------------------------------------ 2. normalisation before keyword matching

@pytest.mark.parametrize("message, family", [
    ("micro_assurances", "assurance"), ("micro-credits", "credit"), ("microcredits", "credit"),
    ("les micro credits", "credit"), ("ta2minat", "assurance"),
])
def test_separators_and_plurals_resolve(message, family):
    assert discovery.extract(message).type == family
    assert discovery.find_notions(message, True), message


def test_plural_strip_only_when_the_singular_is_a_keyword():
    from assistant.knowledge.store import query_tokens
    assert "dinar" not in query_tokens("vous")  # 4 letters: never touched
    assert "temp" not in query_tokens("temps")  # not a keyword: the singular is not added


# ------------------------------------------------------------------ 3. the routing fallback

def test_resolved_notion_id_follows_the_normal_path(client, router):
    r = router(answer("notion", notion_id="NOT-003"))
    body = say(client, UNREADABLE)
    assert body["notion_ids"] == ["NOT-003"] and body["provider"] == "template"  # rendered by code, as usual
    sent = r.calls[0]
    assert sent["user"]["message"] == UNREADABLE and {f["id"] for f in sent["user"]["fiches"]} >= {"NOT-001", "AVA-001"}
    assert "offres" not in sent["user"] and "OFF-" not in json.dumps(sent["user"])  # no offer details, no amounts
    assert sent["schema"]["properties"]["notion_id"]["anyOf"][0]["enum"] == [f["id"] for f in sent["user"]["fiches"]]
    assert sent["timeout"] == settings.model_timeout_seconds


def test_resolved_avantage_renders_gain_and_cost(client, router):
    router(answer("avantage", notion_id="AVA-001"))
    body = say(client, UNREADABLE)
    assert body["notion_ids"] == ["AVA-001"]


def test_resolved_family_continues_the_need_flow(client, router):
    router(answer("besoin", categorie="credit"))
    assert "9addeh" in say(client, UNREADABLE)["reply_text"]  # the normal amount question


def test_an_id_not_in_the_catalogue_is_rejected(client, router):
    before = METRICS.snapshot()["fallback"].get("rejected_bad_id", 0)
    router(answer("notion", notion_id="NOT-999"))
    body = say(client, UNREADABLE)
    assert body["reply_text"] == template.t("inconnu", "arabizi") and body["notion_ids"] == []
    assert METRICS.snapshot()["fallback"]["rejected_bad_id"] == before + 1


def test_a_number_in_the_question_is_rejected(client, router):
    router(answer("unclear", question="Tlawej 3la kridi b 5000 dinar?"))
    body = say(client, UNREADABLE)
    assert body["reply_text"] == template.t("inconnu", "arabizi")  # today's message


@pytest.mark.parametrize("question", ["Votre crédit est garanti, c'est ça ?", "Vous devriez ouvrir un wallet ?",
                                      "Vous parlez de NOT-001 ?"])
def test_question_fails_the_validator_checks(client, router, question):
    router(answer("unclear", question=question))
    assert say(client, "je ne sais pas trop")["reply_text"] == template.t("inconnu", "fr")


def test_question_in_the_wrong_script_is_rejected(client, router):
    router(answer("unclear", question="Que cherchez-vous exactement ?"))
    assert say(client, "عندي مشكلة")["reply_text"] == template.t("inconnu", "ar")


def test_unclear_with_a_good_question_uses_it_with_the_buttons(client, router):
    q = "Tlawej 3la kridi, ta2min wala tawfir?"
    router(answer("unclear", question=q))
    body = say(client, UNREADABLE)
    assert body["reply_text"] == q and body["choices"] == template.type_choices("arabizi")


def test_unclear_without_a_question_says_what_we_can_do(client, router):
    router(answer("unclear"))
    body = say(client, UNREADABLE)
    assert body["reply_text"] == template.t("dernier_recours", "arabizi") and body["choices"]
    assert "nfasserlek chnowa el kridi" in body["reply_text"] and "ta2min tkhalles bel cash" in body["reply_text"]
    assert not any(w in body["reply_text"] for w in NEVER_UNDERSTOOD)


@pytest.mark.parametrize("failure", [ProviderError("timeout"), ProviderError("http_error"), "not json", RuntimeError("x")])
def test_error_or_timeout_gives_todays_answer(client, router, failure):
    r = router(failure)
    assert say(client, UNREADABLE)["reply_text"] == template.t("inconnu", "arabizi")
    assert len(r.calls) == 1  # one attempt, never retried


def test_model_fallback_false_reproduces_today_exactly(client, router, monkeypatch):
    r = router(answer("notion", notion_id="NOT-001"))
    monkeypatch.setattr(settings, "model_fallback", False)
    for message, style in ((UNREADABLE, "arabizi"), ("je ne sais pas trop", "fr"), ("I have a problem", "en")):
        body = say(client, message)
        assert body["reply_text"] == template.t("inconnu", style) and body["choices"] == template.type_choices(style)
    assert r.calls == []


def test_never_runs_when_the_code_classified(client, router):
    r = router(answer("notion", notion_id="NOT-003"))
    say(client, "n7eb kridi")           # besoin
    say(client, "chnowa el kridi?")     # notion with a fiche
    say(client, "salam")                # greeting
    assert r.calls == []


def test_never_runs_on_an_answer_to_a_pending_question(client, router):
    r = router(answer("notion", notion_id="NOT-003"))
    t1 = say(client, "n7eb kridi")
    say(client, UNREADABLE, t1["session_id"])
    assert r.calls == []


def test_health_counts_the_fallback(client, router):
    router(answer("notion", notion_id="NOT-001"))
    before = METRICS.snapshot()["fallback"]
    say(client, UNREADABLE)
    after = client.get("/health").json()["model"]["fallback"]
    assert after["fired"] == before["fired"] + 1 and after["resolved"] == before["resolved"] + 1


# ------------------------------------------------------------------ secure mode: never the cloud

class Recorder(Router):
    pass


def test_secure_mode_never_calls_a_cloud_provider_on_this_path(client, monkeypatch):
    groq, claude = Recorder(answer("notion", notion_id="NOT-001")), Recorder(answer("notion", notion_id="NOT-001"), "claude")
    local = Recorder(answer("notion", notion_id="NOT-002"), "ollama")
    monkeypatch.setattr(settings, "force_provider", "")
    monkeypatch.setattr(settings, "llm_mode", "prod")
    monkeypatch.setattr(pipeline, "groq_provider", lambda: groq)
    monkeypatch.setattr(pipeline, "claude_provider", lambda: claude)
    monkeypatch.setattr(pipeline, "ollama_provider", lambda: local)
    body = say(client, UNREADABLE, secure=True)
    assert body["notion_ids"] == ["NOT-002"] and len(local.calls) >= 1
    assert groq.calls == [] and claude.calls == []


def test_secure_mode_without_a_local_model_skips_the_step(client, monkeypatch):
    groq = Recorder(answer("notion", notion_id="NOT-001"))
    monkeypatch.setattr(settings, "force_provider", "")
    monkeypatch.setattr(pipeline, "groq_provider", lambda: groq)
    monkeypatch.setattr(pipeline, "ollama_provider", lambda: None)
    body = say(client, UNREADABLE, secure=True)
    assert body["reply_text"] == template.t("inconnu", "arabizi") and groq.calls == []


# ------------------------------------------------------------------ the schema itself

def test_schema_enums_are_the_real_ids_and_nothing_else():
    s = fallback.schema(["NOT-001", "AVA-001"])
    assert s["properties"]["intent"]["enum"] == ["notion", "avantage", "besoin", "hors_sujet", "unclear"]
    assert s["properties"]["notion_id"]["anyOf"][0]["enum"] == ["NOT-001", "AVA-001"]
    assert s["properties"]["categorie"]["anyOf"][0]["enum"] == ["credit", "epargne", "assurance", "paiement"]
    assert set(s["required"]) == set(s["properties"]) and s["additionalProperties"] is False
    assert fallback.schema([])["properties"]["notion_id"] == {"type": "null"}


def test_last_resort_strings_carry_no_pressure_or_commitment():
    from assistant.guard.validate import _COMMITMENT_RE, _PRESSURE_RE
    for style, text in template.T["dernier_recours"].items():
        assert not _PRESSURE_RE.search(text) and not _COMMITMENT_RE.search(text), style
