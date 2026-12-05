"""API contract, always-reply boundary, intent rules, languages, scrubbed unanswered log. The product flow itself
(FinAll platform) is in test_finall_flow.py."""

import json

import pytest
from fastapi.testclient import TestClient

from assistant import pipeline
from assistant.api import app
from assistant.knowledge import discovery
from assistant.tests.finall_stub import envelope
from assistant.settings import settings


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "show_fictitious", True)
    return TestClient(app)


def say(client, message, sid=None, **extra):
    r = client.post("/assistant/chat", json={"message": message, "session_id": sid, **extra})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["reply_text"].strip() and body["provider"] == "template"
    return body


def unanswered_rows():
    path = settings.unanswered_log_file
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


# ------------------------------------------------------------------ never 500

@pytest.mark.parametrize("message, apology", [
    ("Je voudrais un crédit", "Désolé"),
    ("n7eb kridi", "Sam7ni"),
    ("نحب كريدي", "سامحني"),
])
def test_exception_inside_turn_still_replies_200(client, monkeypatch, message, apology):
    def boom(*a, **k):
        raise RuntimeError("forced failure inside the pipeline")
    monkeypatch.setattr(discovery, "extract", boom)
    body = say(client, message)
    assert apology in body["reply_text"]
    assert body["offer_ids"] == [] and body["session_id"]


def test_empty_message_is_answered(client):
    assert say(client, "")["choices"]


# ------------------------------------------------------------------ contract and health

def test_response_contract(client):
    body = say(client, "aslema")
    assert set(body) == {"session_id", "reply_text", "offer_ids", "notion_ids", "choices", "fictif_ids",
                         "lang", "script", "provider", "stt", "products", "data_source", "data_snapshot_at"}
    assert body["products"] == [] and body["data_source"] is None
    assert body["stt"] is None  # typed, not spoken


def test_stt_meta_is_echoed_for_voice_messages(client):
    stt = {"path": "groq_whisper", "lang_sent": "ar", "raw": "نحب كريد", "ms": 1234}
    body = say(client, "نحب كريدي", stt=stt)
    assert body["stt"] == stt
    r = client.post("/assistant/chat", json={"message": "n7eb kridi", "stt": {"path": "siri", "raw": "x"}})
    assert r.status_code == 422  # only the three real paths


def test_secure_flag_accepted_and_ignored_until_phase5(client):
    a = say(client, "n7eb kridi", secure=True)
    b = say(client, "n7eb kridi", secure=False)
    assert a["reply_text"] == b["reply_text"]


def test_health_says_what_the_bot_will_do(client, monkeypatch):
    monkeypatch.setattr(settings, "show_fictitious", False)
    h = client.get("/health").json()
    assert h["status"] == "ok"
    assert (h["llm_mode"], h["secure_mode"], h["show_fictitious"]) == (settings.llm_mode, settings.secure_mode, False)
    assert h["fiches"]["notions"]["chargees"] == 5 and h["fiches"]["notions"]["rejets"] == []
    assert "offres" not in h["fiches"]  # products are the platform's, not ours
    assert "template" in h["providers"] and "finall_api" in h


def test_catalogue_has_no_products_any_more(client, monkeypatch):
    c = client.get("/catalogue").json()
    assert c["offres"] == [] and len(c["notions"]) == 5
    monkeypatch.setattr(settings, "show_fictitious", False)
    assert client.get("/catalogue").json() == {"offres": [], "notions": []}


# ------------------------------------------------------------------ intent and discovery

def test_request_beats_definition(client):
    body = say(client, "n7eb ta2min")  # a need verb with a product word, no explain-verb
    assert body["notion_ids"] == [] and body["offer_ids"] == []
    assert body["reply_text"] == "Chnowa t7eb t7mi?"  # the category question, not the definition


def test_explain_verb_with_a_product_word_is_a_notion(client):
    # User rule (live run): an explain-verb (chnowa, na3ref, fasarli...) AND a product word is a notion, never a
    # besoin, even with a need verb or an amount. This sentence was a besoin before the rule.
    assert say(client, "chnowa el kridi eli yalzemni?")["notion_ids"] == ["NOT-001"]


def test_definition_question_is_a_notion(client):
    assert say(client, "chnowa el kridi?")["notion_ids"] == ["NOT-001"]


def test_choice_buttons_drive_the_flow(client):
    t1 = say(client, "ana 7rayfi")  # an activity but nothing to protect -> the category question, 8 buttons
    assert t1["reply_text"] == "Chnowa t7eb t7mi?" and len(t1["choices"]) == 8
    t2 = say(client, t1["choices"][0], t1["session_id"])  # "sa77a": the button is the answer
    assert t2["notion_ids"] == [] and "wileya" in t2["reply_text"]  # next: the governorate


def test_unknown_message_offers_buttons_that_work(client):
    t1 = say(client, "n7eb khedma mel bank")
    assert t1["choices"] == ["kridi", "tawfir", "ta2min", "wallet"]
    t2 = say(client, "ta2min", t1["session_id"])
    assert t2["notion_ids"] == [] and t2["reply_text"] == "Chnowa t7eb t7mi?"


def test_off_topic_is_refused_politely(client):
    body = say(client, "chnowa el meteo lyoum?")
    assert body["offer_ids"] == [] and body["notion_ids"] == [] and body["choices"]


def test_contexte_describes_the_product_on_screen(client):
    body = say(client, "C'est quoi ce produit ?", contexte="pr-new-enda-micro-assurance-hosp")
    assert body["offer_ids"] == ["pr-new-enda-micro-assurance-hosp"] and body["products"][0]["name"].startswith("Micro")
    assert "Allocation journalière de 100 dinars" in body["reply_text"]  # cover, as the platform publishes it
    assert "Exclusions : non publié" in body["reply_text"]  # a null field is "not published", never filled in
    assert "Informations à confirmer à l'agence" in body["reply_text"]  # status incomplete


# ------------------------------------------------------------------ languages

def test_english_reply_translates_the_platform_reasons(client):
    sid = say(client, "I need health insurance")["session_id"]
    for answer in ("Kairouan", "Farmer", "By season"):
        body = say(client, answer, sid)
    assert body["lang"] == "en" and body["offer_ids"] == ["pr-mae-sahtek"]
    assert "On the FinAll platform, 26 insurances fit your profile" in body["reply_text"]
    assert "2 M A E agencies in your governorate (Kairouan)" in body["reply_text"]
    assert "Price not published: ask the agency for a quote." in body["reply_text"]


def test_msa_gets_the_arabic_script_summary(client):
    body = say(client, "ما هو القرض الصغير؟")
    assert body["lang"] == "ar" and body["script"] == "arabic" and body["notion_ids"] == ["NOT-001"]
    assert "الكريدي هو فلوس" in body["reply_text"] and "Un crédit est" not in body["reply_text"]


# ------------------------------------------------------------------ fictitious marker and unanswered log

def test_fictitious_notion_is_always_marked(client):
    body = say(client, "chnowa el kridi?")
    assert body["fictif_ids"] == ["NOT-001"] and "[mithel wahmi]" in body["reply_text"]


def test_unanswered_log_is_scrubbed(client):
    say(client, "ismi Amira Ben Salah, noumrou 22 123 456, 3andi mochkla kbira", "sess-pii")
    rows = unanswered_rows()
    assert rows, "an unanswered message must be logged"
    raw = json.dumps(rows, ensure_ascii=False)
    assert "22 123 456" not in raw and "Amira" not in raw
    assert rows[-1]["session_id"] == "sess-pii" and "[NOM]" in rows[-1]["message"]


def test_no_match_is_logged_scrubbed(client, finall):
    empty = envelope("recommend_products")
    empty["data"]["recommendations"] = []
    finall.routes[("POST", "recommend/")] = empty
    say(client, "Je cherche une assurance santé à Sousse, je suis artisan payé chaque mois, mon tel +216 22 123 456",
        "sess-nomatch")
    rows = unanswered_rows()
    assert rows and rows[-1]["kind"] == "besoin_sans_produit"
    assert "22 123 456" not in rows[-1]["message"]


def test_bare_number_without_a_pending_question_is_not_an_amount(client):
    assert say(client, "3000")["offer_ids"] == []


def test_one_thing_per_question(client):
    for msg in ("n7eb ta2min", "Je voudrais une assurance", "I want insurance"):
        text = say(client, msg)["reply_text"]
        assert text.count("?") == 1, text


@pytest.mark.parametrize("message", [
    "3000 dinar kredi istiyorum",
    "Ich brauche einen Kredit von 3000 Dinar",
    "Voglio un microcredito di 3000 dinari",
    "Quiero un microcrédito de 3000 dinares",
    "Quero um empréstimo",
])
def test_unsupported_language_is_told_in_english_and_never_recommended(client, message):
    body = say(client, message)
    assert body["lang"] == "en" and body["offer_ids"] == [] and body["notion_ids"] == []
    assert all(w in body["reply_text"] for w in ("Derja", "Arabizi", "Arabic", "French", "English"))
    assert unanswered_rows()[-1]["kind"] == "langue_non_supportee"


@pytest.mark.parametrize("message", ["oui merci", "ana artisane", "sa77a", "3000 dinar", "merci beaucoup",
                                     "ana mra", "dinar", "mille"])
def test_supported_short_messages_are_not_taken_for_a_foreign_language(client, message):
    assert pipeline.foreign_language(message, "auto") is None
