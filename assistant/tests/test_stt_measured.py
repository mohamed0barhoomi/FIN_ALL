"""Whisper mishearings measured on the user's PC on 5 December 2026 (Groq whisper-large-v3; Tunisian, Maghreb, noisy and
slow neural-voice speech; voice_tests.py), fixed where they occur: in the transcript, before Salima reads it."""

import pytest

from assistant import voice
from assistant.settings import settings


@pytest.mark.parametrize("heard, fixed", [
    ("قداش النجم ناخو كاريدي", "قداش النجم ناخو كريدي"),
    ("عندي حنوت صغير في صفاقس", "عندي حانوت صغير في صفاقس"),
    ("نحب تأمين صحاه", "نحب تأمين صحة"),
    ("نحب تأمين سحة في القيروان", "نحب تأمين صحة في القيروان"),
    ("يعيش كبيرشا", "يعيشك برشا"),
    ("يعيش كبيرشان", "يعيشك برشا"),
    ("يعيش كبرشا", "يعيشك برشا"),
    ("شنوة فما من عروضا", "شنوة فما من عروض"),
    ("أسلامة سليمة", "عسلامة سليمة"),
])
def test_measured_mishearings_are_fixed(heard, fixed):
    assert voice.fix_stt(heard) == fixed


@pytest.mark.parametrize("text", ["نحب نأمن الكرهبة متاعي", "شنوة تنصحني", "السحر حرام", "عروض الصيف", "سلامة الطريق"])
def test_correct_sentences_are_left_alone(text):
    assert voice.fix_stt(text) == text


def test_an_unserved_language_from_auto_detection_is_decoded_again_in_arabic(monkeypatch):
    # Measured: "ما عنديش برشا فلوس" in café noise, language auto -> "Wir haben die schwierigen Follower." (German)
    calls = []

    def fake(audio, language, filename, content_type):
        calls.append(language)
        return ("Wir haben die schwierigen Follower.", "german") if language is None else ("ما عنديش برشا فلوس", "ar")

    monkeypatch.setattr(voice, "transcribe_groq", fake)
    monkeypatch.setattr(voice, "stt_path", lambda secure=False: voice.GROQ_WHISPER)
    r = voice.transcribe(b"x", "auto")
    assert calls == [None, "ar"] and r["text"] == "ما عنديش برشا فلوس" and r["language_retry_from"] == "german"


def test_a_served_language_is_not_decoded_twice(monkeypatch):
    calls = []
    monkeypatch.setattr(voice, "transcribe_groq", lambda a, language, f, c: calls.append(language) or ("Bonjour Salima.", "fr"))
    monkeypatch.setattr(voice, "stt_path", lambda secure=False: voice.GROQ_WHISPER)
    r = voice.transcribe(b"x", "auto")
    assert calls == [None] and r["language_retry_from"] is None


def test_the_prompts_carry_the_insurance_words_and_places():
    assert "تأمين صحة" in voice.STT_PROMPTS["ar"]
    assert "assurance santé" in voice.STT_PROMPTS[None] and not any("Kairouan" in p or "القيروان" in p for p in voice.STT_PROMPTS.values())
    assert settings.groq_stt_prompt in (True, False)


@pytest.mark.parametrize("heard, fixed", [
    ("ما عن دي شبيرشا فلوسا؟", "ما عنديش برشا فلوس؟"),
    ("ما عن ديش برشا فلوس؟", "ما عنديش برشا فلوس؟"),
    ("Je cherche une assurance santé à Kérouan.", "Je cherche une assurance santé à Kairouan."),
    ("Je cherche une assurance santé à Térouan.", "Je cherche une assurance santé à Kairouan."),
    ("I need health insurance in Soos.", "I need health insurance in Sousse."),
    ("Hello, Sully Ma.", "Hello, Salima."),
])
def test_second_round_of_measured_mishearings(heard, fixed):
    assert voice.fix_stt(heard) == fixed
