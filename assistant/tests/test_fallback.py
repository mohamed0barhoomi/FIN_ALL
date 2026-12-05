"""Explain-verbs, keyword normalisation, and the model-assisted routing fallback. All offline: stub providers."""

import json

import pytest
from fastapi.testclient import TestClient

from assistant import fallback, pipeline
from assistant.api import app
from assistant.knowledge import discovery, store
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


def answer(intent, notion_id=None, categorie=None):
    return {"intent": intent, "notion_id": notion_id, "categorie": categorie}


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
    assert (body["lang"], body["script"]) == ("tn", "arabizi")


def test_a_need_without_an_explain_verb_is_still_a_need(client):
    assert say(client, "n7eb ta2min")["reply_text"] == "Chnowa t7eb t7mi?"


# ------------------------------------------------------------------ 2. normalisation before keyword matching

@pytest.mark.parametrize("message, family", [
    ("micro_assurances", "assurance"), ("micro-credits", "credit"), ("microcredits", "credit"),
    ("les micro credits", "credit"), ("ta2minat", "assurance"),
])
def test_separators_and_plurals_resolve(message, family):
    assert discovery.extract(message).type == family
    assert store.search_notions(message, show_fictitious=True), message  # the keyword itself is matched
    # (whether it is SERVED is the relevance floor's call: a family word alone does not answer a notion question)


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
    router(answer("besoin", categorie="assurance"))
    assert say(client, UNREADABLE)["reply_text"] == "Chnowa t7eb t7mi?"  # the normal category question


def test_an_id_not_in_the_catalogue_is_rejected(client, router):
    before = METRICS.snapshot()["fallback"].get("rejected_bad_id", 0)
    router(answer("notion", notion_id="NOT-999"))
    body = say(client, UNREADABLE)
    assert body["reply_text"] == template.t("inconnu", "arabizi") and body["notion_ids"] == []
    assert METRICS.snapshot()["fallback"]["rejected_bad_id"] == before + 1


def test_unclear_with_a_family_gets_the_templates_question(client, router):
    router(answer("unclear", categorie="assurance"))
    body = say(client, UNREADABLE)
    expected = template.clarifier_famille("assurance", "arabizi")
    assert body["reply_text"] == expected.reply_text and body["choices"] == expected.choices
    assert body["provider"] == "template"


def test_the_model_writes_no_text():
    s = fallback.schema(["NOT-001"])
    assert "question" not in s["properties"] and "question" not in fallback.Routing.model_fields


def test_a_local_provider_gets_the_local_budget(client, router):
    r = router(answer("notion", notion_id="NOT-003"), name="ollama")
    r.local = True
    say(client, UNREADABLE)
    assert r.calls[0]["timeout"] == settings.local_model_timeout_seconds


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
    t1 = say(client, "n7eb ta2min")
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


# ------------------------------------------------------------------ relevance floor (live run)

@pytest.mark.parametrize("message", ["ahkili 3ala les micro assurances",
                                     "chnya lfar9 mabinet micro assurance w assurance 3adiya",
                                     "fasarli tawa les micro_assurances"])
def test_a_family_word_alone_does_not_serve_a_notion(client, message):
    body = say(client, message)
    assert "NOT-002" not in body["notion_ids"] and body["offer_ids"] == []
    assert body["choices"] and body["reply_text"] != template.t("inconnu", "arabizi")
    assert (body["lang"], body["script"]) == ("tn", "arabizi")


def test_a_real_keyword_still_serves_the_notion(client):
    assert say(client, "chnowa el prime mta3 el ta2min?")["notion_ids"] == ["NOT-002"]


# ------------------------------------------------------------------ never the same answer twice in a row

def test_the_same_notion_twice_says_we_covered_it(client):
    t1 = say(client, "chnowa el kridi?")
    t2 = say(client, "chnowa el kridi?", t1["session_id"])
    assert t1["notion_ids"] == ["NOT-001"]
    assert t2["notion_ids"] == [] and t2["reply_text"] == template.t("deja_dit", "arabizi")
    t3 = say(client, "chnowa el kridi?", t1["session_id"])
    assert t3["notion_ids"] == ["NOT-001"]  # not a loop: after the reminder the answer is available again


# ------------------------------------------------------------------ an adjective is not a requirement

@pytest.mark.parametrize("message", ["assurance sghira", "n7eb assurance rkhisa", "une petite assurance"])
def test_size_and_quality_adjectives_are_not_criteria(message):
    ex = discovery.extract(message)
    assert ex.type == "assurance" and ex.categorie is None and ex.objet is None


def test_assurance_sghira_never_says_nothing_covers_sghira(client):
    body = say(client, "assurance sghira")
    assert "sghira" not in body["reply_text"]


def test_free_answer_adjective_is_not_the_protected_thing():
    assert discovery.free_answer("sghira") in (None, "")


# ------------------------------------------------------------------ secure mode warms the local model

def test_secure_mode_warms_the_local_model_at_startup(monkeypatch):
    from assistant.providers import ollama
    calls = []
    monkeypatch.setattr(ollama, "warm_in_background", lambda: calls.append(1))
    monkeypatch.setattr(settings, "secure_mode", True)
    with TestClient(app):
        pass
    assert calls == [1]
    monkeypatch.setattr(settings, "secure_mode", False)
    with TestClient(app):
        pass
    assert calls == [1]
