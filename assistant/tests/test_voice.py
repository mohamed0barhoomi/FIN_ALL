"""Phase 4': voice endpoints. No model and no network here: transcribe / edge-tts are replaced by fakes.

Privacy is the point: the audio never touches the disk, and in secure mode the text never goes to edge-tts.
"""

import hashlib
import logging

import httpx2
import pytest
import starlette.formparsers
from fastapi.testclient import TestClient
from openai import OpenAI

from assistant import voice
from assistant.providers import keypool
from assistant.api import app
from assistant.settings import settings

AUDIO = b"\x1aE\xdf\xa3fake-webm-bytes" * 100


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def fake_stt(monkeypatch):
    seen = []

    def _transcribe(audio, lang=None, secure=False, filename="", content_type=""):
        seen.append(audio)
        return {"ok": True, "text": "n7eb kridi", "raw_text": "n7eb kridi", "detected_lang": "ar",
                "language_probability": 0.9, "script": "latin"}
    monkeypatch.setattr(voice, "transcribe", _transcribe)
    return seen


@pytest.fixture
def fake_tts(monkeypatch):
    seen = []

    def _synth(text, lang):
        seen.append((text, lang))
        return b"ID3fake-mp3"
    monkeypatch.setattr(voice, "synthesize", _synth)
    return seen


# ------------------------------------------------------------------ STT

def test_stt_reads_the_audio_in_memory_only(client, fake_stt, monkeypatch):
    def no_disk(*a, **k):
        raise AssertionError("the audio must never be spooled to a temporary file")
    monkeypatch.setattr(starlette.formparsers, "SpooledTemporaryFile", no_disk)
    r = client.post("/api/voice/stt", files={"audio": ("q.webm", AUDIO, "audio/webm")}, data={"lang": "auto"})
    assert r.status_code == 200 and r.json()["text"] == "n7eb kridi"
    assert fake_stt == [AUDIO]  # exactly the bytes sent


def test_stt_is_allowed_in_secure_mode(client, fake_stt, monkeypatch):
    monkeypatch.setattr(settings, "secure_mode", True)  # local whisper: nothing leaves the machine
    assert client.post("/api/voice/stt", files={"audio": ("q.webm", AUDIO, "audio/webm")}).json()["ok"]


def test_stt_rejects_oversized_audio_before_transcribing(client, fake_stt, monkeypatch):
    monkeypatch.setattr(voice, "MAX_AUDIO_BYTES", 1000)
    r = client.post("/api/voice/stt", files={"audio": ("q.webm", b"x" * 200_000, "audio/webm")})
    assert r.status_code == 413 and r.json()["error_code"] == "STT_TOO_LONG" and fake_stt == []


@pytest.mark.parametrize("kwargs, code", [
    ({"content": b"raw", "headers": {"content-type": "audio/webm"}}, "STT_MULTIPART_EXPECTED"),
    ({"files": {"other": ("q.webm", AUDIO, "audio/webm")}}, "STT_NO_AUDIO"),
])
def test_stt_bad_requests(client, fake_stt, kwargs, code):
    assert client.post("/api/voice/stt", **kwargs).json()["error_code"] == code


def test_stt_busy_and_failure_are_reported_not_raised(client, monkeypatch):
    def busy(*a, **k):
        raise voice.SttBusy()
    monkeypatch.setattr(voice, "transcribe", busy)
    r = client.post("/api/voice/stt", files={"audio": ("q.webm", AUDIO, "audio/webm")})
    assert r.status_code == 503 and r.json()["error_code"] == "STT_BUSY"

    def crash(*a, **k):
        raise RuntimeError("decoder")
    monkeypatch.setattr(voice, "transcribe", crash)
    assert client.post("/api/voice/stt", files={"audio": ("q.webm", AUDIO, "audio/webm")}).json()["error_code"] == "STT_FAILED"


# ------------------------------------------------------------------ TTS

def test_tts_returns_mp3(client, fake_tts):
    r = client.post("/api/voice/tts", json={"text": "Bonjour", "lang": "fr"})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/mpeg" and r.content == b"ID3fake-mp3"


def test_tts_refuses_in_secure_mode(client, fake_tts, monkeypatch):
    """edge-tts sends the text to Microsoft: in secure mode it must never be called."""
    monkeypatch.setattr(settings, "secure_mode", True)
    r = client.post("/api/voice/tts", json={"text": "ismi Amira, noumrou 22 123 456", "lang": "tn"})
    assert r.status_code == 403 and r.json()["error_code"] == "TTS_REFUSED_SECURE_MODE"
    assert fake_tts == []


def test_tts_refuses_a_secure_request_even_when_the_server_is_not(client, fake_tts):
    r = client.post("/api/voice/tts", json={"text": "Bonjour", "lang": "fr", "secure": True})
    assert r.status_code == 403 and fake_tts == []


def test_tts_failure_lets_the_browser_speak(client, monkeypatch):
    def down(text, lang):
        raise OSError("no network")
    monkeypatch.setattr(voice, "synthesize", down)
    r = client.post("/api/voice/tts", json={"text": "Bonjour", "lang": "fr"})
    assert r.status_code == 502 and r.json()["error_code"] == "TTS_FAILED"


def test_arabizi_is_transliterated_for_the_tunisian_voice(client, fake_tts):
    client.post("/api/voice/tts", json={"text": "n7eb kridi", "lang": "tn", "script": "arabizi"})
    text, lang = fake_tts[-1]
    assert lang == "tn" and any("؀" <= ch <= "ۿ" for ch in text)


def test_voices():
    assert voice.voice_for("tn") == "ar-TN-ReemNeural" and voice.voice_for("ar") == "ar-SA-ZariyahNeural"
    assert voice.voice_for("fr") == "fr-FR-DeniseNeural" and voice.voice_for("en") == "en-US-JennyNeural"


def test_tts_cache_is_in_memory_and_bounded(monkeypatch):
    import edge_tts

    calls = []

    class FakeCommunicate:
        def __init__(self, text, voice_name):
            calls.append((text, voice_name))

        def stream_sync(self):
            yield {"type": "WordBoundary"}
            yield {"type": "audio", "data": b"mp3-part"}

    monkeypatch.setattr(edge_tts, "Communicate", FakeCommunicate)
    monkeypatch.setattr(voice, "_TTS_CACHE", type(voice._TTS_CACHE)())
    monkeypatch.setattr(voice, "_TTS_CACHE_MAX", 2)
    assert voice.synthesize("un", "fr") == b"mp3-part"
    voice.synthesize("un", "fr")
    assert len(calls) == 1  # second time from the cache
    voice.synthesize("deux", "fr")
    voice.synthesize("trois", "fr")
    assert len(voice._TTS_CACHE) == 2 and ("fr-FR-DeniseNeural", hashlib.sha256(b"un").hexdigest()) not in voice._TTS_CACHE


# ------------------------------------------------------------------ STT paths: Groq Whisper first, local fallback



@pytest.fixture
def groq_on(monkeypatch):
    monkeypatch.setattr(settings, "groq_api_key", "gsk_test_not_real")
    monkeypatch.setattr(settings, "stt_provider", "groq_whisper")
    monkeypatch.setattr(settings, "secure_mode", False)


@pytest.fixture
def groq_mock(monkeypatch):
    """The real openai SDK against an httpx2 MockTransport. `respond` decides the HTTP answer."""
    state = {"requests": [], "respond": lambda req: httpx2.Response(200, json={"text": "نحب كريد", "language": "arabic"})}

    def handler(request):
        state["requests"].append(request)
        return state["respond"](request)

    client = OpenAI(api_key="gsk_test_not_real", base_url="https://groq.invalid/openai/v1", max_retries=0,
                    http_client=httpx2.Client(transport=httpx2.MockTransport(handler)))
    monkeypatch.setattr(keypool, "_make_client", lambda api_key, base_url: client)
    keypool.reset_pool()
    return state


@pytest.fixture
def local_mock(monkeypatch):
    calls = []

    def _local(audio, language):
        calls.append(language)
        return "نحن كريد ب-3000 دينارن", language, 0.9
    monkeypatch.setattr(voice, "transcribe_local", _local)
    return calls


def _form(request) -> bytes:
    return request.content if isinstance(request.content, bytes) else b"".join(request.stream)


@pytest.mark.parametrize("hint, sent", [("tn", b"ar"), ("ar", b"ar"), ("fr", b"fr"), ("en", b"en")])
def test_groq_whisper_is_the_default_and_forces_the_language(groq_on, groq_mock, local_mock, hint, sent):
    r = voice.transcribe(AUDIO, hint)
    assert r["stt_path"] == "groq_whisper" and r["fallback_reason"] is None and local_mock == []
    body = _form(groq_mock["requests"][0])
    assert groq_mock["requests"][0].url.path.endswith("/audio/transcriptions")
    assert b'name="model"' in body and b"whisper-large-v3" in body
    assert b'name="language"' in body and b"\r\n\r\n" + sent + b"\r\n" in body
    assert AUDIO in body
    assert r["text"] == "نحب كريدي" and r["detected_lang"] == "ar"  # finance fix applied to Groq's text too


def test_no_hint_means_no_forced_language(groq_on, groq_mock, local_mock):
    voice.transcribe(AUDIO, None)
    assert b'name="language"' not in _form(groq_mock["requests"][0])


# One key and no wait (conftest): a 429, a 5xx or a 401 set the only key aside -> all_keys_exhausted.
# A 400 is the request's fault, not the key's -> http_error.
@pytest.mark.parametrize("status, reason", [(429, "all_keys_exhausted"), (503, "all_keys_exhausted"),
                                            (401, "all_keys_exhausted"), (400, "http_error")])
def test_groq_failure_falls_back_to_local_whisper(groq_on, groq_mock, local_mock, status, reason):
    groq_mock["respond"] = lambda req: httpx2.Response(status, json={"error": {"message": "x"}})
    r = voice.transcribe(AUDIO, "tn")
    assert r["stt_path"] == "faster_whisper" and r["fallback_reason"] == reason
    assert local_mock == ["ar"] and len(groq_mock["requests"]) == 1  # no immediate retry
    assert r["text"] == "نحن كريدي ب-3000 دينار"


def test_groq_unreachable_falls_back_to_local_whisper(groq_on, groq_mock, local_mock):
    def down(req):
        raise httpx2.ConnectError("no route", request=req)
    groq_mock["respond"] = down
    r = voice.transcribe(AUDIO, "ar")
    assert r["stt_path"] == "faster_whisper" and r["fallback_reason"] == "unreachable"
    assert len(groq_mock["requests"]) == 1  # no network: never tried key after key


@pytest.mark.parametrize("setup", ["secure_request", "secure_setting", "provider_local", "no_key"])
def test_local_whisper_only_paths_never_reach_groq(groq_on, groq_mock, local_mock, monkeypatch, setup):
    secure = setup == "secure_request"
    if setup == "secure_setting":
        monkeypatch.setattr(settings, "secure_mode", True)
    if setup == "provider_local":
        monkeypatch.setattr(settings, "stt_provider", "faster_whisper")
    if setup == "no_key":
        monkeypatch.setattr(settings, "groq_api_key", "")
    r = voice.transcribe(AUDIO, "tn", secure=secure)
    assert r["stt_path"] == "faster_whisper" and groq_mock["requests"] == [] and local_mock == ["ar"]


def test_endpoint_passes_lang_and_secure(client, groq_on, groq_mock, local_mock):
    r = client.post("/api/voice/stt", files={"audio": ("q.webm", AUDIO, "audio/webm")},
                    data={"lang": "tn", "secure": "true"}).json()
    assert r["stt_path"] == "faster_whisper" and r["language_forced"] == "ar" and groq_mock["requests"] == []
    r = client.post("/api/voice/stt", files={"audio": ("q.webm", AUDIO, "audio/webm")}, data={"lang": "fr"}).json()
    assert r["stt_path"] == "groq_whisper" and r["language_forced"] == "fr"


def test_health_names_the_active_stt_path(client, groq_on, monkeypatch):
    assert client.get("/health").json()["stt_path"] == "groq_whisper"
    monkeypatch.setattr(settings, "secure_mode", True)
    assert client.get("/health").json()["stt_path"] == "faster_whisper"


@pytest.mark.parametrize("raw, fixed", [
    ("نحن كريد ب-3000 دينارن", "نحن كريدي ب-3000 دينار"),
    ("نحن ناخذ كريجي", "نحن ناخذ كريدي"),
    ("شنوة واثكريدي", "شنوة هو الكريدي"),
    ("نحب تأمين صحيحي", "نحب تأمين صحي"),
    ("نخلص مية ديناره في الشهري", "نخلص مية دينار في الشهر"),
    ("نحبوا ألف دينارا", "نحبوا ألف دينار"),
    ("نحبك ريدي بشنب دا مشروعاً", "نحب كريدي بشنب دا مشروعاً"),
    ("نحبك برشا", "نحبك برشا"),                # "I love you" alone stays
    ("الكريدي متاعي", "الكريدي متاعي"),        # already right: untouched
    ("بالكريدي", "بالكريدي"),
    ("الشهري", "الشهري"),                      # "monthly" alone stays
    ("نحن نحب قرض", "نحن نحب قرض"),            # نحن is a real word: never rewritten
])
def test_finance_stt_fixes(raw, fixed):
    assert voice.fix_stt(raw) == fixed


# ------------------------------------------------------------------ whisper settings, two-model switch, Groq prompt

import faster_whisper
import numpy as np
from types import SimpleNamespace

from assistant.settings import Settings


def test_whisper_settings_defaults_and_empty_means_default():
    s = Settings(_env_file=None, whisper_beam_size="", whisper_model="", whisper_model_tn="", whisper_device="",
                 whisper_compute_type="", whisper_word_timestamps="", whisper_second_pass="",
                 whisper_retry_budget_seconds="", groq_stt_model="")
    assert (s.whisper_model, s.whisper_model_tn, s.whisper_device, s.whisper_compute_type) == ("small", "", "cpu", "int8")
    assert s.whisper_beam_size == 5  # ours is the fallback: accuracy over speed (Dalila ships 1)
    assert not s.whisper_word_timestamps  # segment scores only: words cost 0.3-0.5 s for nothing
    assert s.whisper_prompt and s.whisper_second_pass and s.whisper_retry_budget_seconds == 5.0
    assert s.groq_stt_model == "whisper-large-v3"
    assert Settings(_env_file=None, whisper_beam_size="2", whisper_model="medium").whisper_beam_size == 2


@pytest.mark.parametrize("value, used", [(0, 1), (-3, 1), (1, 1), (5, 5), (9, 5)])
def test_beam_size_is_clamped_like_dalila(monkeypatch, value, used):
    monkeypatch.setattr(settings, "whisper_beam_size", value)
    assert voice.beam_size() == used


PHRASE = {"ar": "نحب كريدي باش نبدا", "fr": "je veux un crédit", "en": "i want a loan"}


def said(model, language):
    """What the fake model 'hears': a phrase in the decode language, tagged with the model's name."""
    return f"{PHRASE[language]} {model}"


class FakeWhisper:
    loads = []

    def __init__(self, name, device="auto", compute_type="default", **kw):
        if name == "broken-tn":
            raise OSError("model not found")
        self.name, self.kw, self.calls = name, kw, []
        FakeWhisper.loads.append((name, kw))

    def detect_language(self, audio):
        return "ar", 0.6, [("ar", 0.6), ("fa", 0.3), ("fr", 0.1)]

    def transcribe(self, audio, language=None, **kw):
        self.calls.append((language, kw))
        quality = self.quality.get(language, -0.2) if hasattr(self, "quality") else -0.2
        return iter([SimpleNamespace(text=said(self.name, language), avg_logprob=quality, no_speech_prob=0.1)]), None


@pytest.fixture
def fake_whisper(monkeypatch):
    FakeWhisper.loads = []
    monkeypatch.setattr(faster_whisper, "WhisperModel", FakeWhisper)
    monkeypatch.setattr(faster_whisper, "decode_audio", lambda f, sampling_rate=16000: np.zeros(16000, dtype=np.float32))
    monkeypatch.setattr(voice, "_model", None)
    monkeypatch.setattr(voice, "_model_tn", None)
    monkeypatch.setattr(settings, "whisper_model", "small")
    monkeypatch.setattr(settings, "whisper_model_tn", "")
    monkeypatch.setattr(settings, "whisper_beam_size", 5)
    return FakeWhisper


def test_general_model_settings_and_cpu_threads(fake_whisper):
    import os
    text, lang, prob = voice.transcribe_local(AUDIO, "fr")
    assert (text, lang, prob) == (said("small", "fr"), "fr", None)
    name, kw = fake_whisper.loads[0]
    assert name == "small" and kw["cpu_threads"] == min(8, os.cpu_count() or 4)
    kw = voice._model.calls[0][1]
    assert kw["beam_size"] == 5 and kw["word_timestamps"] is False and kw["initial_prompt"] == voice.STT_PROMPTS["fr"]


def test_tunisian_model_when_language_is_locked_to_ar(fake_whisper, monkeypatch):
    monkeypatch.setattr(settings, "whisper_model_tn", "derja-ct2")
    assert voice.transcribe_local(AUDIO, "ar")[0] == said("derja-ct2", "ar")
    assert voice.transcribe_local(AUDIO, "fr")[0] == said("small", "fr")
    assert voice.transcribe_local(AUDIO, None)[0] == said("derja-ct2", "ar")  # stage-1 probe locked "ar"
    assert [n for n, _ in fake_whisper.loads] == ["small", "derja-ct2"]
    assert "cpu_threads" not in fake_whisper.loads[1][1]  # as in Dalila: only the general model sets it


def test_no_tunisian_model_configured_means_the_general_one(fake_whisper):
    assert voice.transcribe_local(AUDIO, "ar")[0] == said("small", "ar")
    assert [n for n, _ in fake_whisper.loads] == ["small"]


def test_failed_tunisian_model_is_never_retried_and_speech_still_works(fake_whisper, monkeypatch, caplog):
    monkeypatch.setattr(settings, "whisper_model_tn", "broken-tn")
    caplog.set_level(logging.WARNING, logger="finall.voice")
    assert voice.transcribe_local(AUDIO, "ar")[0] == said("small", "ar")
    assert voice._model_tn is False and "Failed to load WHISPER_MODEL_TN='broken-tn'" in caplog.text
    caplog.clear()
    assert voice.transcribe_local(AUDIO, "ar")[0] == said("small", "ar")
    assert "Failed to load" not in caplog.text  # the False sentinel: no second attempt


def test_second_pass_only_for_auto_language_and_keeps_the_better_decode(fake_whisper, monkeypatch):
    voice.whisper()
    voice._model.quality = {"ar": -1.2, "fr": -0.3}  # the probe says ar, but the ar decode is poor
    assert voice.transcribe_local(AUDIO, None)[:2] == (said("small", "fr"), "fr")
    voice._model.calls.clear()
    assert voice.transcribe_local(AUDIO, "ar")[0] == said("small", "ar")  # forced language: one decode, no second pass
    assert len(voice._model.calls) == 1
    monkeypatch.setattr(settings, "whisper_second_pass", False)
    voice._model.calls.clear()
    assert voice.transcribe_local(AUDIO, None)[0] == said("small", "ar") and len(voice._model.calls) == 1


def test_groq_gets_the_language_and_the_finance_prompt(groq_on, groq_mock, local_mock, monkeypatch):
    voice.transcribe(AUDIO, "tn")
    body = _form(groq_mock["requests"][0])
    assert b'name="prompt"' in body and voice.STT_PROMPTS["ar"].encode() in body
    assert b'name="language"' in body
    monkeypatch.setattr(settings, "groq_stt_prompt", False)
    voice.transcribe(AUDIO, "tn")
    assert b'name="prompt"' not in _form(groq_mock["requests"][1])
    monkeypatch.setattr(settings, "groq_stt_prompt", True)
    voice.transcribe(AUDIO, None)
    # Changed 5 December 2026 (measured on the PC, voice_tests/prompt_experiment2.json): with no language, the mixed
    # Derja + French prompt goes too; it fixed code-switched speech and changed no pure-language sentence tried.
    body = _form(groq_mock["requests"][2])
    assert voice.STT_PROMPTS[None].encode() in body and b'name="language"' not in body


class ScriptedWhisper:
    """answers[(language, prompted)] = (text, avg_logprob, no_speech_prob); probs = detect_language's list."""

    def __init__(self, answers, probs=(("ar", 0.7), ("fr", 0.2), ("en", 0.1))):
        self.answers, self.probs, self.calls = answers, list(probs), []

    def detect_language(self, audio):
        return self.probs[0][0], self.probs[0][1], self.probs

    def transcribe(self, audio, language=None, initial_prompt=None, **kw):
        self.calls.append((language, initial_prompt is not None))
        text, lp, nsp = self.answers[(language, initial_prompt is not None)]
        return iter([SimpleNamespace(text=text, avg_logprob=lp, no_speech_prob=nsp)]), None


@pytest.fixture
def scripted(fake_whisper, monkeypatch):
    def plug(answers, **kw):
        model = ScriptedWhisper(answers, **kw)
        monkeypatch.setattr(voice, "_model", model)
        return model
    return plug


ECHO = voice.STT_PROMPTS["ar"]


def test_prompt_echo_on_a_poor_decode_is_redecoded_without_the_prompt(scripted):
    m = scripted({("ar", True): (ECHO, -1.1, 0.7), ("ar", False): ("نحب كريدي", -0.4, 0.1)})
    assert voice.transcribe_local(AUDIO, "ar")[0] == "نحب كريدي"
    assert m.calls == [("ar", True), ("ar", False)]


def test_prompt_echo_on_a_confident_decode_is_kept(scripted):
    m = scripted({("ar", True): (ECHO, -0.2, 0.1)})
    assert voice.transcribe_local(AUDIO, "ar")[0] == ECHO and m.calls == [("ar", True)]


def test_the_prompt_is_sent_on_every_local_pass_and_has_a_kill_switch(scripted, monkeypatch):
    m = scripted({("ar", True): ("نحب كريدي", -0.2, 0.1), ("ar", False): ("نحب كريتي", -0.2, 0.1)})
    assert voice.transcribe_local(AUDIO, "ar")[0] == "نحب كريدي"
    monkeypatch.setattr(settings, "whisper_prompt", False)
    assert voice.transcribe_local(AUDIO, "ar")[0] == "نحب كريتي"
    assert m.calls == [("ar", True), ("ar", False)]


@pytest.mark.parametrize("text, lang, garbled", [
    ("نحب كريدي", "ar", False), ("On l'aime crie-de", "ar", True), ("نحب كريدي", "fr", True),
    ("je veux un crédit", "fr", False), ("Привет", "fr", True), ("اللہ او", "ar", True), ("", "fr", True),
    ("3000", "fr", True), ("kridi 3000 dinar", "en", False),
])
def test_looks_garbled(text, lang, garbled):
    assert voice.looks_garbled(text, lang) is garbled


def test_french_lock_on_derja_speech_is_redecoded_in_arabic(scripted):
    """The "On l'aime" bug: the probe says fr, the fr decode of Derja speech is poor -> the ar decode wins."""
    m = scripted({("fr", True): ("On l'aime crie-de", -0.9, 0.1), ("ar", True): ("نحب كريدي", -0.6, 0.1)},
                 probs=[("fr", 0.6), ("ar", 0.3), ("en", 0.1)])
    assert voice.transcribe_local(AUDIO, None)[:2] == ("نحب كريدي", "ar")
    assert m.calls == [("fr", True), ("ar", True)]


def test_a_confident_latin_decode_is_not_garbled_for_french(scripted):
    """Limit, as in Dalila: Latin text from a fr decode is not "garbled"; only the logprob comparison decides."""
    scripted({("fr", True): ("On l'aime crie-de", -0.5, 0.1), ("ar", True): ("نحب كريدي", -0.6, 0.1)},
             probs=[("fr", 0.6), ("ar", 0.3), ("en", 0.1)])
    assert voice.transcribe_local(AUDIO, None)[1] == "fr"


def test_code_switch_margin_triggers_the_runner_up_even_on_a_good_decode(scripted):
    m = scripted({("fr", True): ("je veux un crédit", -0.3, 0.1), ("ar", True): ("نحب كريدي", -0.5, 0.1)},
                 probs=[("fr", 0.7), ("ar", 0.25), ("en", 0.05)])
    assert voice.transcribe_local(AUDIO, None)[0] == "je veux un crédit"  # tried ar, kept the better fr
    assert m.calls == [("fr", True), ("ar", True)]
    m = scripted({("fr", True): ("je veux un crédit", -0.3, 0.1)}, probs=[("fr", 0.9), ("ar", 0.08), ("en", 0.02)])
    voice.transcribe_local(AUDIO, None)
    assert m.calls == [("fr", True)]  # a clear French margin: one decode


def test_garbled_penalty_decides_the_winner(scripted):
    # pass 1 ar is in Latin script (garbled, -0.4 - 1.0 = -1.4); fr is clean at -0.9 -> fr wins.
    m = scripted({("ar", True): ("je veux kridi", -0.4, 0.1), ("fr", True): ("je veux un crédit", -0.9, 0.1)},
                 probs=[("ar", 0.6), ("fr", 0.3), ("en", 0.1)])
    assert voice.transcribe_local(AUDIO, None)[:2] == ("je veux un crédit", "fr")


def test_at_most_two_decodes(scripted):
    m = scripted({("fr", True): (voice.STT_PROMPTS["fr"], -1.2, 0.8), ("fr", False): ("bof", -1.2, 0.8),
                  ("ar", True): ("نحب كريدي", -0.2, 0.1)}, probs=[("fr", 0.5), ("ar", 0.45), ("en", 0.05)])
    voice.transcribe_local(AUDIO, None)
    assert len(m.calls) == 2  # the anti-echo retry used the second decode: no third


@pytest.mark.parametrize("hint, sent", [("auto", None), ("tn", "ar"), ("ar", "ar"), ("fr", "fr"), (None, None)])
def test_auto_from_the_frontend_means_probe_not_a_forced_language(local_mock, hint, sent):
    """The UI sends 'auto' for fr / en (useVoice.sttLang); tn / ar stay forced to Arabic; fr is still accepted as an
    explicit force."""
    r = voice.transcribe(AUDIO, hint, secure=True)
    assert local_mock == [sent] and r["language_forced"] == sent
