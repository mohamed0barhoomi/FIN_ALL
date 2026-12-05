"""Phase 4: the model step — validator whitelist, retry policy, counters, usage log, prompt size, adapter errors.

No network: fake providers, and the real openai SDK driven through an httpx2 MockTransport.
"""

import json
import time

import httpx2
import pytest
from fastapi.testclient import TestClient
from openai import OpenAI

from assistant import generation, pipeline
from assistant.api import app
from assistant.guard.validate import Rejected, numbers_in, validate
from assistant.knowledge.store import Need, build_facts, load_offres
from assistant.metrics import METRICS
from assistant.providers.base import Completion, ModelOutput, ProviderError
from assistant.providers.openai_compat import OpenAICompatProvider
from assistant.settings import settings

CREDIT_FR = "Je voudrais un crédit de 3000 DT"  # -> OFF-002 (500-5000 DT, 6-36 months, from 50 DT/month)


class Fake:
    """Plays a script of replies: a dict (sent as JSON), a raw string, or a ProviderError."""

    name = "fake"
    model = "fake-model"

    def __init__(self, *script):
        self.script = list(script)
        self.calls = []

    def complete(self, system, user, timeout):
        self.calls.append({"system": system, "user": json.loads(user), "timeout": timeout})
        item = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        if isinstance(item, Exception):
            raise item
        text = item if isinstance(item, str) else json.dumps(item, ensure_ascii=False)
        return Completion(text=text, prompt_tokens=120, completion_tokens=40)


def ok(text, offers=("OFF-002",), notions=()):
    return {"reply_text": text, "offer_ids": list(offers), "notion_ids": list(notions)}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "show_fictitious", True)
    monkeypatch.setattr(settings, "model_styles", "fr,en,ar,arabizi")
    return TestClient(app)


@pytest.fixture
def plug(monkeypatch):
    def _plug(fake):
        monkeypatch.setattr(pipeline, "chain", lambda secure=False: [] if secure else [fake])
        return fake
    return _plug


def chat(client, message, sid=None):
    r = client.post("/assistant/chat", json={"message": message, "session_id": sid})
    assert r.status_code == 200
    return r.json()


def delta(before):
    now = METRICS.snapshot()
    return {"calls": now["calls"] - before["calls"], "accepted": now["accepted"] - before["accepted"],
            "retries": now["retries"] - before["retries"],
            **{r: now["rejected"][r] - before["rejected"][r] for r in now["rejected"]}}


# ------------------------------------------------------------------ accepted reply: model body, code frame

def test_accepted_reply_keeps_the_code_owned_frame(client, plug):
    plug(Fake(ok("Ce microcrédit permet d'emprunter de 500 à 5000 DT sur 6 à 36 mois, donc vos 3000 DT entrent dans la fourchette.")))
    before = METRICS.snapshot()
    body = chat(client, CREDIT_FR)
    assert body["provider"] == "fake" and body["offer_ids"] == ["OFF-002"] and body["fictif_ids"] == ["OFF-002"]
    offer = next(o for o in load_offres() if o.id == "OFF-002")
    assert body["reply_text"].startswith("Ce microcrédit")
    assert offer.source.titre in body["reply_text"] and "[exemple fictif]" in body["reply_text"]
    assert "l'institution" in body["reply_text"]  # the disclaimer, added by code
    assert delta(before) == {**delta(before), "calls": 1, "accepted": 1}


def test_notion_goes_through_the_model_with_its_follow_up_button(client, plug):
    plug(Fake(ok("Un crédit, c'est de l'argent reçu maintenant et remboursé chaque mois, avec un intérêt.",
                 offers=(), notions=("NOT-001",))))
    body = chat(client, "Qu'est-ce qu'un crédit ?")
    assert body["provider"] == "fake" and body["notion_ids"] == ["NOT-001"] and body["choices"] == ["Crédit"]


def test_questions_and_small_talk_never_call_the_model(client, plug):
    fake = plug(Fake(ok("x")))
    chat(client, "n7eb kridi")  # the amount question
    chat(client, "aslema")
    assert fake.calls == []


# ------------------------------------------------------------------ number whitelist

@pytest.mark.parametrize("text", [
    "Il y a 2 offres possibles ; la 1re vous convient : de 500 à 5000 DT, sur 6 à 36 mois.",
    "En 2026, ce microcrédit étudie une demande de 3000 DT, avec une mensualité dès 50 DT.",
    "Le 1er versement est d'au moins 50 DT par mois.",
    "Vos 3 000 DT sont entre 500 et 5 000 DT.",
])
def test_legitimate_numbers_pass(text):
    pack = build_facts("besoin", Need(type="credit", montant_total_dt=3000), lang="fr", script="latin", show_fictitious=True)
    offers = [o for o in pack.offers if o.id == "OFF-002"]
    validate(ModelOutput(**ok(text)), style="fr", offers=offers, notions=[], need=pack.need)


@pytest.mark.parametrize("text, bad", [
    ("Le taux est de 4,5 % par an.", "4.5"),
    ("Vous pouvez emprunter jusqu'à 7000 DT.", "7000"),
    ("Remboursement en 48 mois.", "48"),
])
def test_invented_numbers_are_rejected(text, bad):
    pack = build_facts("besoin", Need(type="credit", montant_total_dt=3000), lang="fr", script="latin", show_fictitious=True)
    with pytest.raises(Rejected) as e:
        validate(ModelOutput(**ok(text)), style="fr", offers=pack.offers[:1], notions=[], need=pack.need)
    assert e.value.reason == "unknown_number" and bad in e.value.detail


def test_arabizi_letter_digits_are_not_numbers():
    assert numbers_in("n7eb 3ardh, 9addeh tetsallef? 3000 dinar w 12DT, el 1er, OFF-002") == [3000.0, 12.0, 1.0]
    assert numbers_in("٣٠٠٠ دينار") == [3000.0]


# ------------------------------------------------------------------ ids, wording, script

def test_bad_id_falls_back_to_the_template(client, plug):
    plug(Fake(ok("Voici une offre adaptée de 500 à 5000 DT.", offers=("OFF-002", "OFF-999"))))
    before = METRICS.snapshot()
    body = chat(client, CREDIT_FR)
    assert body["provider"] == "template" and body["offer_ids"] == ["OFF-002"]
    assert delta(before)["bad_id"] == 1


def test_commitment_wording_is_rejected(client, plug):
    plug(Fake(ok("Votre crédit de 3000 DT est garanti.")))
    before = METRICS.snapshot()
    assert chat(client, CREDIT_FR)["provider"] == "template"
    assert delta(before)["commitment_wording"] == 1


@pytest.mark.parametrize("message, reply", [
    ("n7eb kridi 3000 dinar", "Voici un microcrédit de 500 à 5000 DT qui correspond à votre demande."),  # arabizi asked, French written
    ("نحب كريدي 3000 دينار", "Voici un microcrédit de 500 à 5000 DT qui correspond à votre demande."),  # Arabic asked
    ("I need a loan of 3000 dinars", "Voici un microcrédit de 500 à 5000 DT qui correspond à votre demande."),  # English asked
])
def test_wrong_script_is_rejected_not_loosened(client, plug, message, reply):
    plug(Fake(ok(reply)))
    before = METRICS.snapshot()
    assert chat(client, message)["provider"] == "template"
    assert delta(before)["wrong_script"] == 1


@pytest.mark.parametrize("message, reply", [
    ("n7eb kridi 3000 dinar", "Hedha kridi sghir mta3 Institution Démo B: tnajjem tetsallef bin 500 w 5000 dinar, "
                              "w tkhalles kol chhar men 50 dinar."),
    ("نحب كريدي 3000 دينار", "هذا كريدي صغير يناسبك: تنجم تتسلف بين 500 و 5000 دينار وتخلص كل شهر."),
    ("I need a loan of 3000 dinars", "This microcredit lets you borrow between 500 and 5000 DT, so your 3000 DT fits."),
])
def test_right_script_is_accepted(client, plug, message, reply):
    plug(Fake(ok(reply)))
    assert chat(client, message)["provider"] == "fake"


def test_a_style_left_out_of_model_styles_never_calls_the_model(client, plug, monkeypatch):
    monkeypatch.setattr(settings, "model_styles", "fr,en,ar")
    fake = plug(Fake(ok("Hedha kridi sghir: bin 500 w 5000 dinar.")))
    assert chat(client, "n7eb kridi 3000 dinar")["provider"] == "template" and fake.calls == []


# ------------------------------------------------------------------ retry policy

def test_invalid_json_is_retried_once_then_accepted(client, plug):
    fake = plug(Fake("not json at all", ok("Ce microcrédit va de 500 à 5000 DT.")))
    before = METRICS.snapshot()
    assert chat(client, CREDIT_FR)["provider"] == "fake"
    assert len(fake.calls) == 2 and delta(before)["retries"] == 1 and delta(before)["invalid_json"] == 0


def test_invalid_json_twice_goes_to_the_template(client, plug):
    fake = plug(Fake("{broken"))
    before = METRICS.snapshot()
    assert chat(client, CREDIT_FR)["provider"] == "template"
    assert len(fake.calls) == 2 and delta(before)["invalid_json"] == 1


def test_content_failure_is_never_retried(client, plug):
    fake = plug(Fake(ok("Jusqu'à 9999 DT.")))
    assert chat(client, CREDIT_FR)["provider"] == "template" and len(fake.calls) == 1


def test_transport_error_is_retried_once(client, plug):
    fake = plug(Fake(ProviderError("transport"), ok("Ce microcrédit va de 500 à 5000 DT.")))
    assert chat(client, CREDIT_FR)["provider"] == "fake" and len(fake.calls) == 2


@pytest.mark.parametrize("reason", ["rate_limit", "timeout", "http_error"])
def test_429_timeout_and_4xx_fall_back_without_retry(client, plug, reason):
    fake = plug(Fake(ProviderError(reason)))
    before = METRICS.snapshot()
    body = chat(client, CREDIT_FR)
    assert body["provider"] == "template" and body["offer_ids"] == ["OFF-002"]
    assert len(fake.calls) == 1 and delta(before)[reason] == 1


def test_the_timeout_bounds_the_whole_step(client, plug, monkeypatch):
    monkeypatch.setattr(settings, "model_timeout_seconds", 0.6)

    class Slow(Fake):
        def complete(self, system, user, timeout):
            self.calls.append({"timeout": timeout})
            time.sleep(0.2)
            raise ProviderError("transport")

    fake = plug(Slow())
    assert chat(client, CREDIT_FR)["provider"] == "template"
    assert len(fake.calls) == 1 and fake.calls[0]["timeout"] <= 0.6  # < 1 s left: no retry


def test_a_crashing_provider_never_breaks_the_turn(client, plug):
    class Crash(Fake):
        def complete(self, system, user, timeout):
            raise KeyError("bug")

    plug(Crash())
    assert chat(client, CREDIT_FR)["provider"] == "template"


# ------------------------------------------------------------------ prompt size

def test_prompt_carries_the_minimum():
    pack = build_facts("besoin", Need(type="credit", montant_total_dt=3000), lang="tn", script="arabizi", show_fictitious=True)
    user, offers, notions, _ = generation.build_prompt(pack, "arabizi")
    facts = json.loads(user)
    assert len(facts["offres"]) <= generation.MAX_PROMPT_OFFERS and not notions
    for o in facts["offres"]:
        assert set(o) <= {"id", "nom", "institution", "categorie", "montant_min_dt", "montant_max_dt", "prime_dt_mois",
                          "mensualite_min_dt", "duree_min_mois", "duree_max_mois", "resume"}
        assert "garanties" not in o and "pieces" not in o and "exclusions" not in o
    assert facts["exemple_de_style"] == offers[0].resume_arabizi  # the style example for Arabizi
    assert facts["offres"][0]["resume"] == offers[0].resume_arabizi


def test_prompt_uses_the_summary_in_the_visitor_script():
    pack = build_facts("besoin", Need(type="credit", montant_total_dt=3000), lang="tn", script="arabic", show_fictitious=True)
    facts = json.loads(generation.build_prompt(pack, "ar")[0])
    assert facts["offres"][0]["resume"] == pack.offers[0].resume_derja_ar and "exemple_de_style" not in facts


# ------------------------------------------------------------------ observability

def test_usage_log_and_health_counters(client, plug):
    plug(Fake(ok("Ce microcrédit va de 500 à 5000 DT.")))
    chat(client, CREDIT_FR)
    row = json.loads(settings.usage_log_file.read_text(encoding="utf-8").splitlines()[-1])
    assert row["provider"] == "fake" and row["model"] == "fake-model" and row["outcome"] == "ok"
    assert row["prompt_tokens"] == 120 and row["completion_tokens"] == 40 and isinstance(row["latency_ms"], int)
    h = client.get("/health").json()
    assert h["model"]["accepted"] >= 1 and set(h["model"]["rejected"]) >= {
        "invalid_json", "bad_id", "unknown_number", "wrong_script", "commitment_wording", "timeout", "rate_limit"}
    assert h["model_timeout_seconds"] == settings.model_timeout_seconds


# ------------------------------------------------------------------ the guarantees

def test_force_provider_template_means_no_model_even_with_a_key(monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "gsk_test_not_real")
    monkeypatch.setattr(settings, "groq_model", "some-model")
    monkeypatch.setattr(settings, "force_provider", "template")
    assert pipeline.chain() == []
    monkeypatch.setattr(settings, "force_provider", "")
    assert [p.name for p in pipeline.chain()] == ["groq"]


def test_no_key_means_no_model(monkeypatch):
    monkeypatch.setattr(settings, "force_provider", "")
    monkeypatch.setattr(settings, "groq_api_key", "")
    assert pipeline.chain() == []


# ------------------------------------------------------------------ the real SDK, offline

def _provider(handler):
    p = OpenAICompatProvider("groq", "https://groq.invalid/openai/v1", "gsk_test_not_real", "m")
    p._client = OpenAI(api_key="gsk_test_not_real", base_url="https://groq.invalid/openai/v1", max_retries=0,
                       http_client=httpx2.Client(transport=httpx2.MockTransport(handler)))
    return p


def test_adapter_reads_text_and_usage():
    def handler(request):
        sent = json.loads(request.content)
        assert sent["response_format"] == {"type": "json_object"} and sent["model"] == "m"
        return httpx2.Response(200, json={
            "id": "x", "object": "chat.completion", "created": 0, "model": "m",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": '{"reply_text":"ok"}'}}],
            "usage": {"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18}})
    c = _provider(handler).complete("sys", "{}", timeout=5)
    assert (c.text, c.prompt_tokens, c.completion_tokens) == ('{"reply_text":"ok"}', 11, 7)


@pytest.mark.parametrize("status, reason", [(429, "rate_limit"), (500, "transport"), (503, "transport"),
                                            (401, "http_error"), (404, "http_error")])
def test_adapter_maps_http_errors(status, reason):
    p = _provider(lambda request: httpx2.Response(status, json={"error": {"message": "x"}}))
    with pytest.raises(ProviderError) as e:
        p.complete("sys", "{}", timeout=5)
    assert e.value.reason == reason


def test_adapter_maps_timeouts():
    def handler(request):
        raise httpx2.ReadTimeout("slow", request=request)
    with pytest.raises(ProviderError) as e:
        _provider(handler).complete("sys", "{}", timeout=5)
    assert e.value.reason == "timeout"


def test_secure_mode_never_uses_a_cloud_provider(monkeypatch):
    """We claim confidentiality on stage: in secure mode nothing typed goes to Groq (Phase 5 adds the local model)."""
    monkeypatch.setattr(settings, "groq_api_key", "gsk_test_not_real")
    monkeypatch.setattr(settings, "groq_model", "some-model")
    monkeypatch.setattr(settings, "force_provider", "")
    assert [p.name for p in pipeline.chain()] == ["groq"]
    assert pipeline.chain(secure=True) == []
    monkeypatch.setattr(settings, "secure_mode", True)
    assert pipeline.chain() == []


def test_a_secure_request_gets_the_template(client, plug):
    fake = plug(Fake(ok("Ce microcrédit va de 500 à 5000 DT.")))
    r = client.post("/assistant/chat", json={"message": CREDIT_FR, "secure": True}).json()
    assert r["provider"] == "template" and r["offer_ids"] == ["OFF-002"] and fake.calls == []


# ------------------------------------------------------------------ reply length (padding)

def test_padding_is_rejected_as_too_long():
    from assistant.guard.validate import length_limit
    o = next(x for x in load_offres() if x.id == "OFF-002")
    limit = length_limit("arabizi", [o])
    assert limit == 2 * len(o.resume_arabizi.strip()) + 40
    padded = (o.resume_arabizi.strip() + " ") * 3
    with pytest.raises(Rejected) as e:
        validate(ModelOutput(**ok(padded)), style="arabizi", offers=[o], notions=[], need=None)
    assert e.value.reason == "too_long"


def test_a_reply_as_long_as_its_summary_passes_the_length_check():
    from assistant.guard.validate import check_length
    o = next(x for x in load_offres() if x.id == "OFF-002")
    check_length(o.resume_fr, "fr", [o])
    check_length(o.resume_fr + " " + o.resume_fr, "fr", [o])  # double: still allowed


def test_the_cap_and_the_prompt_ask_for_short_replies():
    from assistant.providers.openai_compat import MAX_COMPLETION_TOKENS
    assert MAX_COMPLETION_TOKENS <= 160
    assert "At most three short sentences" in generation.system_prompt()
