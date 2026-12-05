"""Voice in and out, written small (Dalila's voice.py is not ported: it is tangled into egress, phonetics and the
worker pool).

STT  faster-whisper "small", CPU int8, language auto-detected, VAD on, then derja.clean_stt_tunisian_terms.
     The audio stays in memory (BytesIO): it is never written to disk and never leaves the machine.
TTS  edge-tts (Microsoft's online voices) -> MP3 bytes, cached in memory by (voice, text hash); nothing on disk.
     edge-tts SENDS THE TEXT TO MICROSOFT, so it is refused in secure mode (the browser then speaks locally).
"""

from __future__ import annotations

import hashlib
import io
import logging
import re
import threading
from collections import OrderedDict
from typing import Optional

from assistant.lang.derja import clean_stt_tunisian_terms
from assistant.lang.language import arabizi_to_arabic

log = logging.getLogger("finall.voice")

MAX_AUDIO_BYTES = 10 * 1024 * 1024  # ~10 min of webm/opus; a question is a few seconds
MAX_TTS_CHARS = 1500
STT_WAIT_SECONDS = 15  # one transcription at a time on CPU; a second caller waits this long, then gets STT_BUSY

VOICES = {"tn": "ar-TN-ReemNeural", "ar": "ar-SA-ZariyahNeural", "fr": "fr-FR-DeniseNeural", "en": "en-US-JennyNeural"}
_ARABIC = re.compile(r"[؀-ۿ]")


# ------------------------------------------------------------------ STT

_model = None
_model_lock = threading.Lock()
_stt_slot = threading.Semaphore(1)


def whisper():
    """The WhisperModel singleton, loaded on first use (first load downloads ~0.5 GB, then it is cached)."""
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                from faster_whisper import WhisperModel  # heavy import: only when voice is used
                _model = WhisperModel("small", device="cpu", compute_type="int8")
                log.info("faster-whisper small (cpu, int8) loaded")
    return _model


def warm_in_background() -> None:
    """Load the model at startup without delaying it; a failure only means the first STT call loads it."""
    def _load():
        try:
            whisper()
        except Exception:
            log.exception("STT warm-up failed; the first /api/voice/stt call will retry the load")
    threading.Thread(target=_load, name="whisper-warmup", daemon=True).start()


class SttBusy(Exception):
    pass


def transcribe(audio: bytes) -> dict:
    """Text and detected language of an in-memory recording."""
    if not _stt_slot.acquire(timeout=STT_WAIT_SECONDS):
        raise SttBusy()
    try:
        segments, info = whisper().transcribe(io.BytesIO(audio), language=None, vad_filter=True, beam_size=1)
        raw = " ".join(s.text.strip() for s in segments).strip()  # segments is lazy: decoding happens here
    finally:
        _stt_slot.release()
    text = clean_stt_tunisian_terms(raw)
    return {"ok": bool(text), "text": text, "raw_text": raw, "detected_lang": info.language,
            "language_probability": round(float(info.language_probability), 3),
            "script": "arabic" if _ARABIC.search(text) else "latin"}


# ------------------------------------------------------------------ TTS

_TTS_CACHE: "OrderedDict[tuple[str, str], bytes]" = OrderedDict()
_TTS_CACHE_MAX = 128
_tts_lock = threading.Lock()


def voice_for(lang: str) -> str:
    return VOICES.get(lang, VOICES["fr"])


def speakable(text: str, script: Optional[str] = None) -> str:
    """Arabizi is read by the Tunisian Arabic voice: transliterate it first (Dalila's arabizi_to_arabic)."""
    text = re.sub(r"\s+", " ", text or "").strip()[:MAX_TTS_CHARS]
    return arabizi_to_arabic(text) if script == "arabizi" else text


def synthesize(text: str, lang: str) -> bytes:
    import edge_tts

    voice = voice_for(lang)
    key = (voice, hashlib.sha256(text.encode("utf-8")).hexdigest())
    with _tts_lock:
        if key in _TTS_CACHE:
            _TTS_CACHE.move_to_end(key)
            return _TTS_CACHE[key]
    audio = b"".join(chunk["data"] for chunk in edge_tts.Communicate(text, voice).stream_sync()
                     if chunk.get("type") == "audio" and chunk.get("data"))
    if not audio:
        raise RuntimeError("edge-tts returned no audio")
    with _tts_lock:
        _TTS_CACHE[key] = audio
        while len(_TTS_CACHE) > _TTS_CACHE_MAX:
            _TTS_CACHE.popitem(last=False)
    return audio
