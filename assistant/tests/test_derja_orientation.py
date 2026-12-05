"""The Tunisian test list (5 December 2026): everyday Derja, Arabizi and Arabic script, understood without a model.
Before: "chnowa fama men offres?", "ma3andich barcha flous", "chnowa tans7ni?" fell to "I did not understand" and the
routing model sent them to credit; "Aslamu Aleykum" (Whisper's spelling) was answered "out of my scope"."""

import pytest
from fastapi.testclient import TestClient

from assistant.api import app
from assistant.lang.language import detect_language_and_script


@pytest.fixture
def client():
    return TestClient(app)


def say(client, message, sid=None):
    r = client.post("/assistant/chat", json={"message": message, "session_id": sid})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.parametrize("message, question", [
    ("Chnowa fama men offres?", "Chnowa t7eb t7mi?"),
    ("Chnowa tans7ni?", "Chnowa t7eb t7mi?"),
    ("شنوة فما من عروض؟", "شنوة تحب تحمي؟"),
    ("شنوة تنصحني؟", "شنوة تحب تحمي؟"),
    ("Qu'est-ce que vous me conseillez ?", "Que voulez-vous protéger ?"),
    ("What do you recommend?", "What do you want to protect?"),
])
def test_asking_what_exists_or_for_advice_starts_an_insurance_discovery(client, message, question):
    body = say(client, message)
    assert body["reply_text"].endswith(question) and len(body["choices"]) >= 5  # the platform's categories


@pytest.mark.parametrize("message, ack", [
    ("Ma3andich barcha flous.", "Fhemtek, el budget mte3ek m7doud."),
    ("Nheb haja 3la 9ad budget mte3i.", "Fhemtek, el budget mte3ek m7doud."),
    ("ما عنديش برشا فلوس", "فهمتك، البودجي متاعك محدود."),
    ("نحب حاجة على قد البودجي متاعي", "فهمتك، البودجي متاعك محدود."),
    ("J'ai un petit budget", "Compris, votre budget est limité."),
])
def test_a_limited_budget_is_understood_and_never_priced(client, message, ack):
    text = say(client, message)["reply_text"]
    assert text.startswith(ack) and ("micro" in text.lower() or "ميكرو" in text)
    assert "kridi" not in text.lower() and "الكريدي" not in text


def test_the_budget_line_is_said_once_per_session(client):
    sid = say(client, "Ma3andich barcha flous.")["session_id"]
    again = say(client, "ma3andich flous", sid)["reply_text"]
    assert "budget" not in again.lower()


def test_credit_stays_out_of_the_platform(client):
    text = say(client, "9addech najem nakhou crédit?")["reply_text"]
    assert "ma fihech produits mta3 el kridi" in text


@pytest.mark.parametrize("message", ["Aslamu Aleykum.", "Assalamu alaikum", "Salamu alaykum", "salam 3alikom",
                                     "السلام عليكم", "3aslema"])
def test_every_spelling_of_the_greeting_is_a_greeting(client, message):
    body = say(client, message)
    assert body["reply_text"].startswith(("Ahla!", "أهلا!")) and body["lang"] == "tn"


@pytest.mark.parametrize("message", ["Qu'est-ce que vous me conseillez ?", "Que me conseillez-vous ?"])
def test_french_with_me_stays_french(message):
    assert detect_language_and_script(message)["lang"] == "fr"


@pytest.mark.parametrize("message", ["help me find insurance", "Can you help me?", "Thank you."])
def test_english_stays_english(message):
    assert detect_language_and_script(message)["lang"] == "en"


def test_a_derja_conversation_stays_derja_without_derja_markers(client):
    # Measured: the third voice turn switched to lang "ar" (Saudi voice) mid-conversation.
    sid = say(client, "نحب تأمين صحة")["session_id"]
    assert say(client, "أنا فلاحة في القيروان ودخلي بالموسم", sid)["lang"] == "tn"


def test_standard_arabic_still_switches_to_arabic(client):
    sid = say(client, "نحب تأمين صحة")["session_id"]
    assert say(client, "أريد تأمينا صحيا في القيروان", sid)["lang"] == "ar"


def test_offers_question_with_a_misheard_verb_is_still_a_request(client):
    assert say(client, "شنوة تماما عروض")["reply_text"].endswith("شنوة تحب تحمي؟")


@pytest.mark.parametrize("message", ["نحب اسورانس للكرهبة", "نحب تأمين للدار متاعي", "عندي فوتور ونحب تأمين",
                                     "أريد تأمينا صحيا", "نحب assurance santé في سوسة"])
def test_derja_with_french_words_and_glued_articles_is_understood(client, message):
    text = say(client, message)["reply_text"]
    assert "ما يتماشى" not in text and "ما فهمتكش" not in text and "شنوة تحب تحمي" not in text


@pytest.mark.parametrize("message", ["عندي فوتور ونحب assurance tous risques", "نحب assurance santé في سوسة"])
def test_derja_with_more_french_letters_is_answered_in_derja(client, message):
    body = say(client, message)
    assert body["lang"] == "tn" and body["script"] == "arabic"


def test_whispers_salama_salama_is_a_greeting(client):
    assert say(client, "السلامة السلامة")["reply_text"].startswith("أهلا!")


def test_whispers_salama_greeting_is_answered_in_derja(client):
    assert say(client, "السلامة السلامة")["lang"] == "tn"
