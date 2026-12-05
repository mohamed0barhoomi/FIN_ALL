"""Phase 4': voice endpoints. No model and no network here: transcribe / edge-tts are replaced by fakes.

Privacy is the point: the audio never touches the disk, and in secure mode the text never goes to edge-tts.
"""

import hashlib

import pytest
import starlette.formparsers
from fastapi.testclient import TestClient

from assistant import voice
from assistant.api import app
from assistant.settings import settings

AUDIO = b"\x1aE\xdf\xa3fake-webm-bytes" * 100


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def fake_stt(monkeypatch):
    seen = []

    def _transcribe(audio):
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
    def busy(audio):
        raise voice.SttBusy()
    monkeypatch.setattr(voice, "transcribe", busy)
    r = client.post("/api/voice/stt", files={"audio": ("q.webm", AUDIO, "audio/webm")})
    assert r.status_code == 503 and r.json()["error_code"] == "STT_BUSY"

    def crash(audio):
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
