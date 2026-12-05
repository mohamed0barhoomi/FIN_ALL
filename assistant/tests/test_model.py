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
from assistant.knowledge.store import FactsPack, Need
from assistant.metrics import METRICS
from assistant.providers.base import Completion, ModelOutput, ProviderError
from assistant.providers.openai_compat import OpenAICompatProvider
from assistant.settings import settings
from assistant.tests.finall_stub import envelope

# One message, every recommend_products input: the platform's captured answer (pr-mae-sahtek) in one turn.
REQ_FR = "Je cherche une assurance santé à Kairouan, je suis agricultrice, mes revenus sont saisonniers"
REQ = {"arabizi": "n7eb ta2min sa77a, ana fella7a fel 9ayrawen, dakhli bel mousem",
       "ar": "نحب تأمين صحة، أنا فلاحة في القيروان، دخلي بالموسم",
       "en": "I need health insurance, I am a farmer in Kairouan, paid by season"}
SAHTEK = "pr-mae-sahtek"
GOOD_FR = ("Sahtek de M A E est une assurance santé ouverte aux particuliers, avec 2 agences à Kairouan. "
           "Le tarif n'est pas publié : demandez un devis à l'agence.")


def reco_data():
    return envelope("recommend_products")["data"]


def sahtek_pack(lang="fr", script="latin"):
    d = reco_data()
    return FactsPack(intent="besoin", lang=lang, script=script, need=Need(type="assurance", categorie="health"),
                     products=d["recommendations"], reco=d)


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


def ok(text, offers=(SAHTEK,), notions=()):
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
    plug(Fake(ok(GOOD_FR)))
    before = METRICS.snapshot()
    body = chat(client, REQ_FR)
    assert body["provider"] == "fake" and body["offer_ids"] == [SAHTEK] and body["fictif_ids"] == []
    text = body["reply_text"]
    assert GOOD_FR in text
    assert text.index("26 assurances correspondent") < text.index(GOOD_FR)  # the platform's counts, by code
    assert "https://www.mae.tn/fr/particuliers/sante-individuelle" in text  # source_url, by code
    assert "Informations à confirmer à l'agence" in text  # status incomplete, by code
    assert "l'institution" in text  # the disclaimer, by code
    assert delta(before) == {**delta(before), "calls": 1, "accepted": 1}


def test_notion_goes_through_the_model_with_its_follow_up_button(client, plug):
    plug(Fake(ok("Un crédit, c'est de l'argent reçu maintenant et remboursé chaque mois, avec un intérêt.",
                 offers=(), notions=("NOT-001",))))
    body = chat(client, "Qu'est-ce qu'un crédit ?")
    assert body["provider"] == "fake" and body["notion_ids"] == ["NOT-001"] and body["choices"] == ["Crédit"]


def test_questions_and_small_talk_never_call_the_model(client, plug):
    fake = plug(Fake(ok("x")))
    chat(client, "n7eb ta2min")  # the category question
    chat(client, "aslema")
    assert fake.calls == []


# ------------------------------------------------------------------ number whitelist

@pytest.mark.parametrize("text", [
    "Sur 26 assurances qui vous correspondent, la 1re est Sahtek de M A E.",
    "En 2026, Sahtek a 2 agences dans votre gouvernorat.",
    "312 assurances ne correspondent pas ; Sahtek, oui.",
])
def test_legitimate_numbers_pass(text):
    pack = sahtek_pack()
    validate(ModelOutput(**ok(text)), style="fr", products=pack.products, notions=[], need=pack.need,
             extra_numbers=[26, 312])


@pytest.mark.parametrize("text, bad", [
    ("Le remboursement est de 80 % des frais.", "80"),
    ("Sahtek couvre jusqu'à 5000 DT.", "5000"),
    ("Il y a 14 agences à Kairouan.", "14"),
])
def test_invented_numbers_are_rejected(text, bad):
    pack = sahtek_pack()
    with pytest.raises(Rejected) as e:
        validate(ModelOutput(**ok(text)), style="fr", products=pack.products, notions=[], need=pack.need)
    assert e.value.reason == "unknown_number" and bad in e.value.detail


def test_product_ids_are_not_numbers():
    assert numbers_in("pr-mae-sahtek, co-m-a-e, ag-ctama-agence-1200, imf-enda-tamweel") == []


def test_arabizi_letter_digits_are_not_numbers():
    assert numbers_in("n7eb 3ardh, 9addeh tetsallef? 3000 dinar w 12DT, el 1er, NOT-002") == [3000.0, 12.0, 1.0]
    assert numbers_in("٣٠٠٠ دينار") == [3000.0]


# ------------------------------------------------------------------ ids, wording, script

def test_bad_id_falls_back_to_the_template(client, plug):
    plug(Fake(ok(GOOD_FR, offers=(SAHTEK, "pr-invented-product"))))
    before = METRICS.snapshot()
    body = chat(client, REQ_FR)
    assert body["provider"] == "template" and body["offer_ids"] == [SAHTEK]
    assert delta(before)["bad_id"] == 1


def test_commitment_wording_is_rejected(client, plug):
    plug(Fake(ok("Votre remboursement est garanti avec Sahtek.")))
    before = METRICS.snapshot()
    assert chat(client, REQ_FR)["provider"] == "template"
    assert delta(before)["commitment_wording"] == 1


def test_the_coverage_noun_is_not_a_commitment():
    validate(ModelOutput(**ok("Les garanties de Sahtek sont détaillées par la compagnie.")), style="fr",
             products=sahtek_pack().products, notions=[], need=None)


@pytest.mark.parametrize("style", ["arabizi", "ar", "en"])
def test_wrong_script_is_rejected_not_loosened(client, plug, style):
    plug(Fake(ok(GOOD_FR)))  # French written, another language asked
    before = METRICS.snapshot()
    assert chat(client, REQ[style])["provider"] == "template"
    assert delta(before)["wrong_script"] == 1


RIGHT = {
    "arabizi": "Sahtek mta3 M A E ta2min sa77a, mafthou7 lel nas lkol, w famma 2 agences fel 9ayrawen. "
               "Essoum mouch manchour: otlob devis mel agence.",
    "ar": "صحتك متاع M A E تأمين صحة مفتوح للناس الكل، وفما 2 وكالات في القيروان. السوم موش منشور: اطلب تسعيرة من الوكالة.",
    "en": "Sahtek from M A E is a health insurance open to individuals, with 2 agencies in Kairouan. "
          "The price is not published: ask the agency for a quote.",
}


@pytest.mark.parametrize("style", ["arabizi", "ar", "en"])
def test_right_script_is_accepted(client, plug, style):
    plug(Fake(ok(RIGHT[style])))
    assert chat(client, REQ[style])["provider"] == "fake"


def test_a_style_left_out_of_model_styles_never_calls_the_model(client, plug, monkeypatch):
    monkeypatch.setattr(settings, "model_styles", "fr,en,ar")
    fake = plug(Fake(ok(RIGHT["arabizi"])))
    assert chat(client, REQ["arabizi"])["provider"] == "template" and fake.calls == []


# ------------------------------------------------------------------ retry policy

def test_invalid_json_is_retried_once_then_accepted(client, plug):
    fake = plug(Fake("not json at all", ok(GOOD_FR)))
    before = METRICS.snapshot()
    assert chat(client, REQ_FR)["provider"] == "fake"
    assert len(fake.calls) == 2 and delta(before)["retries"] == 1 and delta(before)["invalid_json"] == 0


def test_invalid_json_twice_goes_to_the_template(client, plug):
    fake = plug(Fake("{broken"))
    before = METRICS.snapshot()
    assert chat(client, REQ_FR)["provider"] == "template"
    assert len(fake.calls) == 2 and delta(before)["invalid_json"] == 1


def test_content_failure_is_never_retried(client, plug):
    fake = plug(Fake(ok("Sahtek couvre jusqu'à 9999 DT.")))
    assert chat(client, REQ_FR)["provider"] == "template" and len(fake.calls) == 1


def test_transport_error_is_retried_once(client, plug):
    fake = plug(Fake(ProviderError("transport"), ok(GOOD_FR)))
    assert chat(client, REQ_FR)["provider"] == "fake" and len(fake.calls) == 2


@pytest.mark.parametrize("reason", ["rate_limit", "timeout", "http_error"])
def test_429_timeout_and_4xx_fall_back_without_retry(client, plug, reason):
    fake = plug(Fake(ProviderError(reason)))
    before = METRICS.snapshot()
    body = chat(client, REQ_FR)
    assert body["provider"] == "template" and body["offer_ids"] == [SAHTEK]
    assert len(fake.calls) == 1 and delta(before)[reason] == 1


def test_the_timeout_bounds_the_whole_step(client, plug, monkeypatch):
    monkeypatch.setattr(settings, "model_timeout_seconds", 0.6)

    class Slow(Fake):
        def complete(self, system, user, timeout):
            self.calls.append({"timeout": timeout})
            time.sleep(0.2)
            raise ProviderError("transport")

    fake = plug(Slow())
    assert chat(client, REQ_FR)["provider"] == "template"
    assert len(fake.calls) == 1 and fake.calls[0]["timeout"] <= 0.6  # < 1 s left: no retry


def test_a_crashing_provider_never_breaks_the_turn(client, plug):
    class Crash(Fake):
        def complete(self, system, user, timeout):
            raise KeyError("bug")

    plug(Crash())
    assert chat(client, REQ_FR)["provider"] == "template"


# ------------------------------------------------------------------ prompt size

def test_prompt_carries_the_minimum():
    user, products, notions, extra = generation.build_prompt(sahtek_pack("tn", "arabizi"), "arabizi")
    facts = json.loads(user)
    assert [p["product_id"] for p in facts["produits"]] == [SAHTEK] and not notions
    for p in facts["produits"]:
        assert set(p) <= {"product_id", "name", "company_name", "category_label", "reasons", "to_verify", "status",
                          "local_agencies", "precondition"}
        assert "score" not in p and "score_breakdown" not in p  # the order already carries the score
    assert facts["produits"][0]["reasons"] == reco_data()["recommendations"][0]["reasons"]  # theirs, verbatim
    assert facts["exemple_de_style"] == generation._ARABIZI_EXAMPLE
    assert {26.0, 312.0} <= set(extra)  # the platform's counts may be restated


def test_prompt_carries_only_the_platform_products():
    pack = sahtek_pack()
    user, products, _, _ = generation.build_prompt(pack, "fr")
    assert products == pack.products and "OFF-" not in user and "prime" not in user.replace("la prime", "")


# ------------------------------------------------------------------ observability

def test_usage_log_and_health_counters(client, plug):
    plug(Fake(ok(GOOD_FR)))
    chat(client, REQ_FR)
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
    fake = plug(Fake(ok(GOOD_FR)))
    r = client.post("/assistant/chat", json={"message": REQ_FR, "secure": True}).json()
    assert r["provider"] == "template" and r["offer_ids"] == [SAHTEK] and fake.calls == []


# ------------------------------------------------------------------ reply length (padding)

def _base(rec):
    return " ".join([*rec["reasons"], *rec["to_verify"]])


def test_padding_is_rejected_as_too_long():
    from assistant.guard.validate import length_limit
    rec = reco_data()["recommendations"][0]
    limit = length_limit("fr", [rec])
    assert limit == 2 * len(_base(rec)) + 40
    padded = (_base(rec) + " ") * 3
    with pytest.raises(Rejected) as e:
        validate(ModelOutput(**ok(padded)), style="fr", products=[rec], notions=[], need=None)
    assert e.value.reason == "too_long"


def test_a_reply_as_long_as_its_reasons_passes_the_length_check():
    from assistant.guard.validate import check_length
    rec = reco_data()["recommendations"][0]
    check_length(_base(rec), "fr", [rec])
    check_length(_base(rec) + " " + _base(rec), "fr", [rec])  # double: still allowed


def test_the_cap_and_the_prompt_ask_for_short_replies():
    from assistant.providers.openai_compat import MAX_COMPLETION_TOKENS
    assert MAX_COMPLETION_TOKENS <= 160


def test_gpt_oss_gets_room_to_reason_before_its_answer():
    # Measured on Groq, 5 December 2026: 160 tokens in all -> reasoning used them, empty JSON, 400 json_validate_failed.
    from assistant.providers.openai_compat import MAX_COMPLETION_TOKENS, completion_tokens
    assert completion_tokens("openai/gpt-oss-20b") > MAX_COMPLETION_TOKENS * 3
    assert completion_tokens("qwen3:8b") == MAX_COMPLETION_TOKENS
    assert "At most three short sentences" in generation.system_prompt()
