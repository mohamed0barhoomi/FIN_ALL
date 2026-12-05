"""FastAPI routes (SPEC "API contract").

    .\\.venv\\Scripts\\python.exe -m assistant          (API_PORT from .env, default 8765)
"""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from email.parser import BytesParser
from email.policy import HTTP
from typing import Literal, Optional

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

from assistant import lexicons, pipeline, voice
from assistant.finall import client as finall
from assistant.knowledge.store import fiches_report
from assistant.metrics import METRICS
from assistant.pipeline import ChatRequest, ChatResponse
from assistant.providers import keypool, ollama, status, template
from assistant.settings import settings

log = logging.getLogger("finall.api")



@asynccontextmanager
async def _lifespan(_app: FastAPI):
    lexicons.check()  # a missing or empty lexicon: ERROR in the log and "degraded" in /health, never a crash
    if settings.stt_warmup:
        voice.warm_in_background()
    if settings.secure_mode:
        ollama.warm_in_background()  # the local model's cold start never lands on a visitor
    if settings.finall_prefetch:
        finall.prefetch_in_background()  # the product snapshot on disk: cable out still has products
    yield


app = FastAPI(title="FinAll — assistant d'inclusion financière", version="0.5.0", lifespan=_lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_methods=["GET", "POST"],
                   allow_headers=["*"])


@app.post("/assistant/chat", response_model=ChatResponse)
@app.post("/chat", response_model=ChatResponse, include_in_schema=False)  # stage 5 alias, same contract
def chat(req: ChatRequest) -> ChatResponse:
    return pipeline.safe_turn(req)


# ------------------------------------------------------------------ voice

def _voice_error(status: int, code: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"ok": False, "error_code": code})


async def _read_limited(request: Request, limit: int) -> Optional[bytes]:
    """The request body, in memory, or None past `limit` bytes. Never a temporary file: Starlette's UploadFile
    spools anything above 1 MB to disk, and the audio must never touch the disk."""
    buf = bytearray()
    async for chunk in request.stream():
        buf += chunk
        if len(buf) > limit:
            return None
    return bytes(buf)


def _multipart_parts(body: bytes, content_type: str) -> dict:
    """{field name: (payload bytes, filename, part content type)} parsed in memory with the stdlib email parser."""
    header = b"Content-Type: " + content_type.encode("latin-1") + bytes([13, 10, 13, 10])
    msg = BytesParser(policy=HTTP).parsebytes(header + body)
    if not msg.is_multipart():
        return {}
    return {part.get_param("name", header="content-disposition"):
            (part.get_payload(decode=True), part.get_filename() or "", part.get_content_type())
            for part in msg.iter_parts()}


@app.post("/api/voice/stt")
async def stt(request: Request):
    """Multipart: `audio` (webm/ogg/wav...), `lang` (the UI language: tn|ar|fr|en; tn and ar force Arabic),
    `secure` ("true" forces the local path). Groq Whisper by default, local faster-whisper in secure mode or as
    fallback; never stored. Returns {ok, text, raw_text, detected_lang, language_forced, script, stt_path,
    fallback_reason, ...}."""
    ctype = request.headers.get("content-type", "")
    if not ctype.startswith("multipart/form-data"):
        return _voice_error(415, "STT_MULTIPART_EXPECTED")
    body = await _read_limited(request, voice.MAX_AUDIO_BYTES + 64 * 1024)
    if body is None:
        return _voice_error(413, "STT_TOO_LONG")
    parts = _multipart_parts(body, ctype)
    del body
    audio, filename, audio_type = parts.get("audio") or (b"", "", "")
    if not audio:
        return _voice_error(400, "STT_NO_AUDIO")
    lang = (parts.get("lang") or (b"",))[0].decode("utf-8", "replace").strip() or None
    secure = (parts.get("secure") or (b"",))[0].decode("utf-8", "replace").strip().lower() in ("1", "true", "on")
    try:
        return await run_in_threadpool(voice.transcribe, audio, lang, secure, filename or "question.webm",
                                       audio_type or "audio/webm")
    except voice.SttBusy:
        return _voice_error(503, "STT_BUSY")
    except Exception:
        log.exception("STT failed")
        return _voice_error(500, "STT_FAILED")


class TtsRequest(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    lang: Literal["tn", "ar", "fr", "en"] = "fr"
    script: Optional[Literal["arabic", "arabizi", "latin"]] = None
    secure: bool = False


@app.post("/api/voice/tts")
def tts(req: TtsRequest):
    """MP3 from edge-tts. edge-tts sends the text to Microsoft, so in secure mode it is REFUSED (403) and the
    browser speaks locally instead."""
    if settings.secure_mode or req.secure:
        return _voice_error(403, "TTS_REFUSED_SECURE_MODE")
    try:
        audio = voice.synthesize(voice.speakable(req.text, req.script), req.lang)
    except Exception:
        log.exception("TTS failed")
        return _voice_error(502, "TTS_FAILED")  # the browser voice takes over
    return Response(content=audio, media_type="audio/mpeg", headers={"Cache-Control": "no-store"})


@app.get("/catalogue")
def catalogue() -> dict:
    return pipeline.catalogue()


@app.get("/health")
def health() -> dict:
    degraded = lexicons.degraded()
    return {
        "status": "degraded" if degraded else "ok",
        "degraded": degraded,  # named components running without their data (the bot still answers)
        "components": {"lexicons": lexicons.status()},
        "llm_mode": settings.llm_mode,
        "secure_mode": settings.secure_mode,
        "show_fictitious": settings.show_fictitious,
        "force_provider": settings.force_provider,
        "providers": [p.name for p in pipeline.chain()] + [template.NAME],  # what a turn tries now, in order
        "chain_rule": list(pipeline.chain_names()) + [template.NAME],  # what the mode asks for, configured or not
        "layers": status.layers(),  # per layer: configured, reachable now, live; groq: key count and per-key state
        "model_styles": sorted(settings.model_style_set),
        "model_timeout_seconds": settings.model_timeout_seconds,
        "local_model_timeout_seconds": settings.local_model_timeout_seconds,
        "stt_provider": settings.stt_provider,
        "stt_path": voice.stt_path(),  # what a non-secure recording uses first: the consent text names it
        "groq_keys": keypool.health(),  # count, and per 1-based index: available / minute_limited / day_exhausted
        "model": METRICS.snapshot(),  # calls, retries, accepted, rejected by reason, per style, tokens today
        "fiches": fiches_report(),
        "finall_api": finall.health(),  # whether the platform API answered, and the age of the on-disk snapshot
    }


@app.exception_handler(Exception)
async def _last_resort(request: Request, exc: Exception) -> JSONResponse:
    """Second net behind pipeline.safe_turn (e.g. a failure while serialising the response)."""
    log.exception("unhandled error on %s", request.url.path)
    if request.url.path in ("/assistant/chat", "/chat"):
        return JSONResponse(status_code=200, content={
            "session_id": "", "reply_text": template.t("apology", "fr"), "offer_ids": [], "notion_ids": [],
            "choices": [], "fictif_ids": [], "lang": "fr", "script": "latin", "provider": template.NAME})
    return JSONResponse(status_code=500, content={"status": "error"})
