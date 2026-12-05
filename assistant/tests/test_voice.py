"""Phase 4': voice endpoints. No model and no network here: transcribe / edge-tts are replaced by fakes.

Privacy is the point: the audio never touches the disk, and in secure mode the text never goes to edge-tts.
"""

import hashlib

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
    assert r["stt_path"] == "faster_whisper" and r["fallback_reason"] == "all_keys_exhausted"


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
