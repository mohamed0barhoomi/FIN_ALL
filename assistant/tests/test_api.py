"""Phase 3: API contract, always-reply boundary, discovery rules, templates, scrubbed unanswered log."""

import json

import pytest
from fastapi.testclient import TestClient

from assistant import pipeline
from assistant.api import app
from assistant.knowledge import discovery, store
from assistant.knowledge.store import load_offres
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
                         "lang", "script", "provider", "stt"}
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
    assert h["fiches"]["offres"]["chargees"] == 3 and h["fiches"]["offres"]["rejets"] == []
    assert "template" in h["providers"]


def test_catalogue_respects_show_fictitious(client, monkeypatch):
    assert len(client.get("/catalogue").json()["offres"]) == 3
    monkeypatch.setattr(settings, "show_fictitious", False)
    assert client.get("/catalogue").json() == {"offres": [], "notions": []}


# ------------------------------------------------------------------ intent and discovery

def test_request_beats_definition(client):
    body = say(client, "n7eb kridi")  # a need verb with a product word, no explain-verb
    assert body["notion_ids"] == [] and body["offer_ids"] == []
    assert "9addeh" in body["reply_text"]  # the amount question, not the definition


def test_explain_verb_with_a_product_word_is_a_notion(client):
    # User rule (live run): an explain-verb (chnowa, na3ref, fasarli...) AND a product word is a notion, never a
    # besoin, even with a need verb or an amount. This sentence was a besoin before the rule.
    assert say(client, "chnowa el kridi eli yalzemni?")["notion_ids"] == ["NOT-001"]


def test_definition_question_is_a_notion(client):
    assert say(client, "chnowa el kridi?")["notion_ids"] == ["NOT-001"]


def test_choice_buttons_drive_the_flow(client):
    t1 = say(client, "ana 7rayfi")  # a profile but no product family -> the type question
    assert "naw3 el khedma" in t1["reply_text"] and t1["choices"] == ["kridi", "tawfir", "ta2min", "wallet"]
    t2 = say(client, "ta2min", t1["session_id"])  # the button: a need, not the insurance definition
    # The samples have one kind of insurance: "what do you want to protect?" would have a single button, so it is
    # not asked (Part B); the artisan profile is kept from turn 1.
    assert t2["notion_ids"] == [] and t2["offer_ids"] == ["OFF-001"]


def test_unknown_message_offers_buttons_that_work(client):
    t1 = say(client, "n7eb khedma mel bank")
    assert t1["choices"] == ["kridi", "tawfir", "ta2min", "wallet"]
    t2 = say(client, "kridi", t1["session_id"])
    assert t2["notion_ids"] == [] and "9addeh" in t2["reply_text"]


def test_at_most_two_questions_before_a_recommendation(client):
    t1 = say(client, "n7eb kridi")
    assert t1["offer_ids"] == []  # Q1: amount
    t2 = say(client, "1000 dinar fel 3am", t1["session_id"])
    assert t2["offer_ids"] == [] and "fel chhar" in t2["reply_text"]  # Q2: "c'est par mois ?"
    t3 = say(client, "500 dinar fel 3am", t1["session_id"])
    assert t3["offer_ids"] == ["OFF-002"]  # no third question: recommend with what we have


def test_off_topic_is_refused_politely(client):
    body = say(client, "chnowa el meteo lyoum?")
    assert body["offer_ids"] == [] and body["notion_ids"] == [] and body["choices"]


def test_contexte_describes_the_fiche_on_screen(client):
    body = say(client, "chnowa hedha", contexte="OFF-001")
    assert body["offer_ids"] == ["OFF-001"] and body["fictif_ids"] == ["OFF-001"]


# ------------------------------------------------------------------ ties: never "the" alphabetically first fiche

def test_three_way_tie_shows_two_and_says_how_to_narrow(client, monkeypatch):
    base = load_offres()[1]  # credit 500-5000
    pool = tuple(base.model_copy(update={"id": f"OFF-{i}", "institution": f"Institution Démo {c}",
                                         "public_cible": ["artisan"] if i % 2 else []})
                 for i, c in zip(range(101, 105), "PQRS"))
    monkeypatch.setattr(store, "_offres_loaded", lambda: (pool, ()))
    body = say(client, "Je voudrais un crédit de 3000 DT")
    assert len(body["offer_ids"]) == 2
    assert "4 offres correspondent autant" in body["reply_text"]
    assert "sans ordre de préférence" in body["reply_text"]
    assert "Pour les départager" in body["reply_text"] and "votre activité" in body["reply_text"]


def test_unique_best_is_shown_alone(client):
    body = say(client, "Je voudrais un crédit de 3000 DT")
    assert body["offer_ids"] == ["OFF-002"] and "Voici une offre" in body["reply_text"]


# ------------------------------------------------------------------ languages

def test_english_framing_with_french_detail(client):
    body = say(client, "I need a loan of 3000 dinars")
    assert body["lang"] == "en" and body["offer_ids"] == ["OFF-002"]
    assert body["reply_text"].startswith("(The offer details below are in French.)")
    assert "Here is an offer" in body["reply_text"] and "Microcrédit de 500 à 5000 DT" in body["reply_text"]


def test_msa_gets_the_arabic_script_summary(client):
    body = say(client, "ما هو القرض الصغير؟")
    assert body["lang"] == "ar" and body["script"] == "arabic" and body["notion_ids"] == ["NOT-001"]
    assert "الكريدي هو فلوس" in body["reply_text"] and "Un crédit est" not in body["reply_text"]


# ------------------------------------------------------------------ fictitious marker and unanswered log

def test_fictitious_fiche_is_always_marked(client):
    body = say(client, "Je voudrais un crédit de 3000 DT")
    assert body["fictif_ids"] == ["OFF-002"] and "[exemple fictif]" in body["reply_text"]


def test_no_fictitious_fiche_when_flag_off(client, monkeypatch):
    monkeypatch.setattr(settings, "show_fictitious", False)
    body = say(client, "Je voudrais un crédit de 3000 DT")
    assert body["offer_ids"] == [] and body["fictif_ids"] == []


def test_unanswered_log_is_scrubbed(client):
    say(client, "ismi Amira Ben Salah, noumrou 22 123 456, nheb nchri karhba", "sess-pii")
    rows = unanswered_rows()
    assert rows, "an unanswered message must be logged"
    raw = json.dumps(rows, ensure_ascii=False)
    assert "22 123 456" not in raw and "Amira" not in raw
    assert rows[-1]["session_id"] == "sess-pii" and "[NOM]" in rows[-1]["message"]


def test_no_match_is_logged_scrubbed(client):
    say(client, "Je voudrais un crédit de 900000 DT, mon tel +216 22 123 456", "sess-nomatch")
    rows = unanswered_rows()
    assert rows and rows[-1]["kind"] == "besoin_sans_fiche"
    assert "22 123 456" not in rows[-1]["message"]


# ------------------------------------------------------------------ post-Phase-3 review: bare answers, languages, signs

@pytest.mark.parametrize("answer", ["3000", "3 000", "3 mille", "3k", "3 alef", "٣٠٠٠", "3000 dinar", "3000dt", "3000 DT"])
def test_bare_number_answers_the_amount_question(client, answer):
    t1 = say(client, "n7eb kridi")
    t2 = say(client, answer, t1["session_id"])
    assert t2["offer_ids"] == ["OFF-002"] and (t2["lang"], t2["script"]) == ("tn", "arabizi")


def test_the_question_decides_total_or_monthly(client, monkeypatch):
    seen = []
    real = pipeline.build_facts
    monkeypatch.setattr(pipeline, "build_facts", lambda intent, need, **kw: seen.append(need) or real(intent, need, **kw))
    sid = say(client, "n7eb tawfir")["session_id"]  # "how much each month?"
    say(client, "50", sid)
    assert seen[-1].montant_mensuel_dt == 50 and seen[-1].montant_total_dt is None
    sid = say(client, "n7eb kridi")["session_id"]  # "how much to borrow?"
    say(client, "3000", sid)
    assert seen[-1].montant_total_dt == 3000 and seen[-1].montant_mensuel_dt is None


def test_bare_number_without_a_pending_question_is_not_an_amount(client):
    assert say(client, "3000")["offer_ids"] == []


def test_amount_buttons_parse_back_and_match_an_offer(client):
    t1 = say(client, "Je voudrais un crédit")
    assert t1["choices"] == ["500 DT", "3000 DT", "5000 DT"]  # only amounts some visible offer accepts
    for label in t1["choices"]:
        t1 = say(client, "Je voudrais un crédit")
        assert say(client, label, t1["session_id"])["offer_ids"] == ["OFF-002"]


def test_one_thing_per_question(client):
    for msg in ("n7eb kridi", "Je voudrais un crédit", "I want a loan"):
        text = say(client, msg)["reply_text"]
        assert text.count("?") == 1 and " wala " not in text and " ou " not in text and " or " not in text, text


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


def test_negative_amount_is_ignored_not_flipped(client):
    body = say(client, "n7eb credit -500 dinar")
    assert body["offer_ids"] == [] and "9addeh" in body["reply_text"]  # amount not stated -> the question
    t2 = say(client, "-500", body["session_id"])
    assert t2["offer_ids"] == []


# ------------------------------------------------------------------ ambiguous amounts are confirmed before recommending

def test_ambiguous_amount_is_confirmed_before_recommending(client):
    first = say(client, "je veux un crédit de 2 millions")
    assert not first["offer_ids"] and first["choices"] == ["2 000 DT", "2 000 000 DT"]
    assert "2 000 DT" in first["reply_text"] and "2 000 000 DT" in first["reply_text"]
    second = say(client, first["choices"][0], first["session_id"])
    assert second["offer_ids"] == ["OFF-002"]


def test_affirm_picks_the_first_reading(client):
    first = say(client, "n7eb kridi b 50.000 DT")
    assert first["choices"] == ["50 000 dinar", "50 dinar"] and not first["offer_ids"]
    second = say(client, "ey", first["session_id"])
    # 50 000 DT: no fiche covers it. Honest: name the amount, then show what exists without it.
    assert "50 000 dinar" in second["reply_text"] and second["offer_ids"] == ["OFF-002"]


@pytest.mark.parametrize("ask,answer", [("n7eb kridi", "khamsa miya dinar"), ("نحب كريدي", "خمسة مية دينار"),
                                        ("je veux un crédit", "mille cinq cents dinars"),
                                        ("n7eb kridi", "alef w khamsa miya")])
def test_spoken_amount_answers_the_question(client, ask, answer):
    first = say(client, ask)
    assert say(client, answer, first["session_id"])["offer_ids"] == ["OFF-002"]
