"""Courtesy phrases decide the style of a first turn (live run: "ahla bik" was answered in French)."""

import pytest
from fastapi.testclient import TestClient

from assistant import pipeline
from assistant.api import app
from assistant.knowledge import discovery
from assistant.providers import template


@pytest.fixture
def client():
    return TestClient(app)


def say(client, message, sid=None):
    r = client.post("/assistant/chat", json={"message": message, "session_id": sid})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.parametrize("message", ["ahla bik", "marhba", "labes", "sbe7 el khir", "ey", "y3aychek",
                                     "aslema", "chna7welek", "bislama", "barcha choukran", "Ahla bik khouya !"])
def test_tunisian_courtesy_in_latin_letters_is_answered_in_arabizi(client, message):
    body = say(client, message)  # fresh session, no history
    assert (body["lang"], body["script"]) == ("tn", "arabizi"), body
    assert body["reply_text"] in {template.t(k, "arabizi") for k in ("greet", "wellbeing", "thanks", "bye", "ack")}


@pytest.mark.parametrize("message", ["أهلا بيك", "مرحبا", "صباح الخير", "لاباس", "يعيشك", "بسلامة"])
def test_tunisian_courtesy_in_arabic_letters_is_answered_in_arabic_script(client, message):
    body = say(client, message)
    assert (body["lang"], body["script"]) == ("tn", "arabic"), body


@pytest.mark.parametrize("message, lang", [("bonjour", "fr"), ("Bonjour !", "fr"), ("merci beaucoup", "fr"),
                                           ("hello", "en"), ("thank you", "en"), ("good morning", "en")])
def test_french_and_english_courtesy_force_their_own_style(client, message, lang):
    body = say(client, message)
    assert (body["lang"], body["script"]) == (lang, "latin"), body


def test_greeting_reply_text_matches_the_style(client):
    assert say(client, "ahla bik")["reply_text"] == template.t("greet", "arabizi")
    assert say(client, "أهلا بيك")["reply_text"] == template.t("greet", "ar")
    assert say(client, "bonjour")["reply_text"] == template.t("greet", "fr")


def test_an_established_session_style_is_kept(client):
    t1 = say(client, "Bonjour, je voudrais comprendre ce qu'est un microcrédit")
    assert t1["lang"] == "fr"
    t2 = say(client, "ok", t1["session_id"])
    assert (t2["lang"], t2["script"]) == ("fr", "latin")


def test_a_courtesy_phrase_does_not_override_a_session_style():
    s = pipeline.Session()
    s.style, s.lang, s.script = "fr", "fr", "latin"
    assert pipeline.resolve_style("ey", "auto", s) == ("fr", "fr", "latin")


@pytest.mark.parametrize("message", ["la banque", "salam n7eb kridi", "hello je veux un crédit", "ok", "bonjour salam",
                                     "merci, n7eb kridi b 3000"])
def test_only_a_courtesy_phrase_alone_and_in_one_language_decides(message):
    assert discovery.courtesy(message) is None


def test_longest_phrase_wins_merci_barcha_is_tunisian():
    assert discovery.courtesy("merci barcha").lang == "tn"
    assert discovery.courtesy("merci").lang == "fr"
