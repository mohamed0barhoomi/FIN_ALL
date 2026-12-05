"""Voice in and out, written small (Dalila's voice.py is not ported: it is tangled into egress, phonetics and the
worker pool).

STT, server-side only (the browser recognizer locks one language and uploads to Google; it is no longer the path):
  a) groq_whisper (default, not in secure mode): whisper-large-v3 on Groq, same key pool as the chat (keypool.py), the audio sent from
     memory. The audio LEAVES THE MACHINE (to Groq).
  b) faster_whisper: local WHISPER_MODEL (small, CPU int8, beam 5, VAD; all WHISPER_* settings), optional
     WHISPER_MODEL_TN when the language is locked to "ar" (Dalila's two-model switch); used in secure mode, when STT_PROVIDER=faster_whisper, when no
     Groq key is set, and when Groq fails (unreachable, 429, any error). Nothing leaves the machine.
  Language: forced to "ar" when the UI language is tn or ar (a short Derja utterance gives auto-detection too
  little signal and it guesses French); fr / en forced likewise; auto only with no hint.
  Then derja.clean_stt_tunisian_terms, then FINANCE_STT_FIXES (our own list, measured, below).
  The audio is never written to disk.
TTS  edge-tts (Microsoft's online voices) -> MP3 bytes, cached in memory by (voice, text hash); nothing on disk.
     edge-tts SENDS THE TEXT TO MICROSOFT, so it is refused in secure mode (the browser then speaks locally).
"""

from __future__ import annotations

import hashlib
import io
import logging
import os
import re
import threading
import time
from collections import OrderedDict
from typing import Optional

from assistant.lang.derja import clean_stt_tunisian_terms
from assistant.lang.language import arabizi_to_arabic
from assistant.settings import settings

log = logging.getLogger("finall.voice")

MAX_AUDIO_BYTES = 25 * 1024 * 1024  # Groq's upload limit; a spoken question is a few seconds
MAX_TTS_CHARS = 1500
STT_WAIT_SECONDS = 15  # one local transcription at a time on CPU; a second caller waits this long, then STT_BUSY

VOICES = {"tn": "ar-TN-ReemNeural", "ar": "ar-SA-ZariyahNeural", "fr": "fr-FR-DeniseNeural", "en": "en-US-JennyNeural"}
_ARABIC = re.compile(r"[؀-ۿ]")

GROQ_WHISPER = "groq_whisper"
FASTER_WHISPER = "faster_whisper"


# ------------------------------------------------------------------ finance corrections (layered after Dalila's)

# Measured 2026-12-05 with faster-whisper small, language "ar", on edge-tts ar-TN sentences (a synthetic voice, not
# real speakers: extend this list with what the demo laptop hears). Heard correctly, no rule: قرض توفير محفظة مية ألف.
# Left alone on purpose: نحب -> نحن ("we" is a real word; the product word alone already makes the need).
_AR = "ء-ي"
_B = rf"(?<![{_AR}])"   # Arabic word start
_E = rf"(?![{_AR}])"    # Arabic word end
FINANCE_STT_FIXES: list[tuple[re.Pattern, str]] = [
    # الكريدي heard glued to the word before it: "هو الكريدي" -> "واثكريدي"
    (re.compile(rf"{_B}[{_AR}]+ث(?:كريد|كريج)[يى]?{_E}"), "هو الكريدي"),
    # "نحب كريدي" heard with the k glued to the verb: "نحبك ريدي" (measured, edge-tts ar-TN)
    (re.compile(rf"{_B}نحبك\s+ريدي{_E}"), "نحب كريدي"),
    (re.compile(rf"{_B}(ال)?(?:كريد|كريج)[يى]?{_E}"), lambda m: (m.group(1) or "") + "كريدي"),  # كريد, كريجي
    (re.compile(rf"{_B}دينار[نهاة]{_E}"), "دينار"),          # دينارن, ديناره, دينارا
    (re.compile(rf"{_B}صحيحي{_E}"), "صحي"),                  # تأمين صحيحي
    (re.compile(rf"{_B}في\s+الشهري{_E}"), "في الشهر"),       # في الشهري
]


def fix_stt(raw: str) -> str:
    text = clean_stt_tunisian_terms(raw)
    for pat, repl in FINANCE_STT_FIXES:
        text = pat.sub(repl, text)
    return re.sub(r"\s+", " ", text).strip()


def stt_language(lang_hint: Optional[str]) -> Optional[str]:
    """Whisper language code for the UI language: tn and ar are both "ar" — never auto for them."""
    return {"tn": "ar", "ar": "ar", "fr": "fr", "en": "en"}.get((lang_hint or "").lower())


def stt_path(secure: bool = False) -> str:
    """Which recognizer a request will try first (what the consent text must name)."""
    if secure or settings.secure_mode or settings.stt_provider == FASTER_WHISPER or not settings.groq_key_count:
        return FASTER_WHISPER
    return GROQ_WHISPER


# ------------------------------------------------------------------ local faster-whisper

# Two slots, as in Dalila's get_whisper_model: None = not loaded yet, False = the Tunisian model failed to load
# (never retried: a missing Derja model must never break speech, the general model answers).
_model = None
_model_tn = None
_model_lock = threading.Lock()
_stt_slot = threading.Semaphore(1)

_PROBE_LANGS = ("fr", "ar", "en")
LOW_LOGPROB = -0.75
HIGH_NO_SPEECH = 0.65
_RUNNER_UP = {"fr": "ar", "ar": "fr", "en": "ar"}


def beam_size() -> int:
    return max(1, min(5, int(settings.whisper_beam_size)))  # Dalila's clamp


def whisper(lang_hint: Optional[str] = None):
    """(WhisperModel, name). Ported from Dalila's get_whisper_model (voice.py 562-599): WHISPER_MODEL_TN when
    lang_hint == "tn" and it is set, else WHISPER_MODEL (cpu_threads=min(8, cpu_count)). Loaded on first use."""
    global _model, _model_tn
    tn_name = (settings.whisper_model_tn or "").strip()
    if (lang_hint or "").lower().strip() == "tn" and tn_name:
        if _model_tn is None:
            with _model_lock:
                if _model_tn is None:
                    try:
                        from faster_whisper import WhisperModel
                        _model_tn = WhisperModel(tn_name, device=settings.whisper_device,
                                                 compute_type=settings.whisper_compute_type)
                        log.info("faster-whisper Tunisian model %s loaded", tn_name)
                    except Exception:
                        log.warning("Failed to load WHISPER_MODEL_TN='%s'; falling back to '%s'", tn_name,
                                    settings.whisper_model)
                        _model_tn = False
        if _model_tn not in (None, False):
            return _model_tn, tn_name
    if _model is None:
        with _model_lock:
            if _model is None:
                from faster_whisper import WhisperModel  # heavy import: only when voice is used
                _model = WhisperModel(settings.whisper_model, device=settings.whisper_device,
                                      compute_type=settings.whisper_compute_type,
                                      cpu_threads=min(8, os.cpu_count() or 4))
                log.info("faster-whisper %s (%s, %s) loaded", settings.whisper_model, settings.whisper_device,
                         settings.whisper_compute_type)
    return _model, settings.whisper_model


def warm_in_background() -> None:
    """Load the model at startup without delaying it; a failure only means the first local call loads it."""
    def _load():
        try:
            whisper()
        except Exception:
            log.exception("STT warm-up failed; the first local transcription will retry the load")
    threading.Thread(target=_load, name="whisper-warmup", daemon=True).start()


class SttBusy(Exception):
    pass


def _probe_language(model, audio_np) -> tuple[str, float]:
    """Stage 1 (Dalila): lock the language to fr / ar / en on the first 6 s, no prompt."""
    try:
        _lang, _p, all_probs = model.detect_language(audio_np[: 16000 * 6])
        probs = {code: p for code, p in all_probs if code in _PROBE_LANGS}
        if probs:
            best = max(probs, key=probs.get)
            return best, float(probs[best])
    except Exception:
        log.debug("language probe failed; defaulting to fr", exc_info=True)
    return "fr", 0.0


def _decode(model, audio_np, language: str):
    segments, info = model.transcribe(audio_np, language=language, beam_size=beam_size(), best_of=1,
                                      word_timestamps=settings.whisper_word_timestamps, vad_filter=True,
                                      condition_on_previous_text=False)
    segs = list(segments)  # lazy: decoding happens here
    text = " ".join(s.text.strip() for s in segs if s.text.strip()).strip()
    lps = [float(s.avg_logprob) for s in segs if getattr(s, "avg_logprob", None) is not None]
    nsp = [float(s.no_speech_prob) for s in segs if getattr(s, "no_speech_prob", None) is not None]
    return text, (sum(lps) / len(lps) if lps else -9.9), (max(nsp) if nsp else 0.0)


def transcribe_local(audio: bytes, language: Optional[str]) -> tuple[str, Optional[str], Optional[float]]:
    """-> (raw text, language decoded, probe probability or None when the language was forced).

    language forced (tn/ar -> "ar", fr, en): one decode. None: stage-1 probe locks fr/ar/en; if pass 1 is poor
    (mean logprob < -0.75 or no-speech > 0.65), WHISPER_SECOND_PASS re-decodes once in the runner-up language
    inside WHISPER_RETRY_BUDGET_SECONDS and keeps the more confident one. Locked "ar" + WHISPER_MODEL_TN set
    -> the Tunisian model (or the general one if it failed to load)."""
    if not _stt_slot.acquire(timeout=STT_WAIT_SECONDS):
        raise SttBusy()
    try:
        from faster_whisper import decode_audio
        t0 = time.perf_counter()
        audio_np = decode_audio(io.BytesIO(audio), sampling_rate=16000)
        model, name = whisper()
        prob = None
        locked = language
        if locked is None:
            locked, prob = _probe_language(model, audio_np)
        if locked == "ar" and (settings.whisper_model_tn or "").strip():
            model, name = whisper(lang_hint="tn")
        t1 = time.perf_counter()
        text, lp, nsp = _decode(model, audio_np, locked)
        first = time.perf_counter() - t1
        if (language is None and settings.whisper_second_pass and (lp < LOW_LOGPROB or nsp > HIGH_NO_SPEECH)
                and settings.whisper_retry_budget_seconds - (time.perf_counter() - t0) > first * 1.15 + 0.1):
            alt_lang = _RUNNER_UP[locked]
            try:
                alt_text, alt_lp, _ = _decode(model, audio_np, alt_lang)
                if alt_text and alt_lp > lp:
                    text, locked = alt_text, alt_lang
            except Exception:
                log.debug("second pass (%s) failed; keeping pass 1", alt_lang, exc_info=True)
        log.info("local STT %s, lang %s, beam %d: %d ms", name, locked, beam_size(),
                 int((time.perf_counter() - t0) * 1000))
    finally:
        _stt_slot.release()
    return text, locked, (round(prob, 3) if prob is not None else None)


# ------------------------------------------------------------------ Groq Whisper

class GroqSttError(Exception):
    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason


_LANG_NAMES = {"arabic": "ar", "french": "fr", "english": "en"}

# T1.1: with the language, a short prompt in the visitor's words biases Whisper toward the finance vocabulary it
# otherwise mishears (كريدي heard كريد / كريجي, دينار heard دينارن). Vocabulary only, no sentence to echo back.
STT_PROMPTS = {
    "ar": "كريدي، قرض، سلفة، توفير، تأمين صحي، محفظة، دينار، مية، ألف، مليون، في الشهر",
    "fr": "crédit, microcrédit, prêt, épargne, assurance santé, portefeuille, dinars, par mois",
    "en": "credit, microcredit, loan, savings, health insurance, wallet, dinars, per month",
}


def transcribe_groq(audio: bytes, language: Optional[str], filename: str, content_type: str) -> tuple[str, Optional[str]]:
    """POST /audio/transcriptions on Groq (openai 3.63 SDK: audio.transcriptions.create, checked with inspect),
    through the key pool shared with the chat (keypool.py): rotation, waits, STT_TIMEOUT_SECONDS as the budget.
    The file goes as an in-memory (name, bytes, type) tuple. Raises GroqSttError, never an HTTP error."""
    from assistant.providers.keypool import KeysUnavailable, get_pool

    pool = get_pool()
    if pool is None:
        raise GroqSttError("all_keys_exhausted", "no key")
    kwargs = {"language": language} if language else {}
    if settings.groq_stt_prompt and language in STT_PROMPTS:
        kwargs["prompt"] = STT_PROMPTS[language]

    def op(client, remaining):
        return client.audio.transcriptions.with_raw_response.create(
            file=(filename or "question.webm", audio, content_type or "audio/webm"),
            model=settings.groq_stt_model, response_format="verbose_json", temperature=0.0,
            timeout=remaining, **kwargs)

    try:
        r, _key = pool.run(op, timeout=settings.stt_timeout_seconds, label="groq-stt", learn_tpm=False)
    except KeysUnavailable as e:
        raise GroqSttError(e.reason, str(e)) from None
    except Exception as e:  # never a raw error to the endpoint: the local model answers
        raise GroqSttError("transport", type(e).__name__) from None
    detected = getattr(r, "language", None)
    detected = _LANG_NAMES.get(str(detected).lower(), detected) if detected else language
    return (getattr(r, "text", "") or "").strip(), detected


# ------------------------------------------------------------------ the endpoint's function

def transcribe(audio: bytes, lang_hint: Optional[str] = None, secure: bool = False,
               filename: str = "question.webm", content_type: str = "audio/webm") -> dict:
    """Text of an in-memory recording, with the path that produced it (stt_path) and, if Groq failed, why."""
    language = stt_language(lang_hint)
    path = stt_path(secure)
    fallback_reason = None
    probability = None
    t0 = time.monotonic()
    if path == GROQ_WHISPER:
        try:
            raw, detected = transcribe_groq(audio, language, filename, content_type)
        except GroqSttError as e:
            log.warning("Groq Whisper failed (%s); falling back to local faster-whisper", e)
            fallback_reason, path = e.reason, FASTER_WHISPER
    if path == FASTER_WHISPER:
        raw, detected, probability = transcribe_local(audio, language)
    text = fix_stt(raw)
    return {"ok": bool(text), "text": text, "raw_text": raw, "detected_lang": detected,
            "language_probability": probability, "language_forced": language,
            "script": "arabic" if _ARABIC.search(text) else "latin",
            "stt_path": path, "fallback_reason": fallback_reason,
            "latency_ms": int((time.monotonic() - t0) * 1000)}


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
