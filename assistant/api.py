"""FastAPI routes (SPEC "API contract").

    .\\.venv\\Scripts\\python.exe -m uvicorn assistant.api:app --reload --port 8000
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

from assistant import pipeline, voice
from assistant.knowledge.store import fiches_report
from assistant.metrics import METRICS
from assistant.pipeline import ChatRequest, ChatResponse
from assistant.providers import template
from assistant.settings import settings

log = logging.getLogger("finall.api")



@asynccontextmanager
async def _lifespan(_app: FastAPI):
    if settings.stt_warmup:
        voice.warm_in_background()
    yield


app = FastAPI(title="FinAll — assistant d'inclusion financière", version="0.5.0", lifespan=_lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_methods=["GET", "POST"],
                   allow_headers=["*"])


@app.post("/assistant/chat", response_model=ChatResponse)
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


def _multipart_field(body: bytes, content_type: str, name: str) -> Optional[bytes]:
    msg = BytesParser(policy=HTTP).parsebytes(b"Content-Type: " + content_type.encode("latin-1") + b"\r\n\r\n" + body)
    if not msg.is_multipart():
        return None
    for part in msg.iter_parts():
        if part.get_param("name", header="content-disposition") == name:
            return part.get_payload(decode=True)
    return None


@app.post("/api/voice/stt")
async def stt(request: Request):
    """Multipart field `audio` (webm/ogg/wav...). Transcribed locally by faster-whisper, never stored, so it is
    allowed in secure mode. Returns {ok, text, raw_text, detected_lang, language_probability, script}."""
    ctype = request.headers.get("content-type", "")
    if not ctype.startswith("multipart/form-data"):
        return _voice_error(415, "STT_MULTIPART_EXPECTED")
    body = await _read_limited(request, voice.MAX_AUDIO_BYTES + 64 * 1024)
    if body is None:
        return _voice_error(413, "STT_TOO_LONG")
    audio = _multipart_field(body, ctype, "audio")
    del body
    if not audio:
        return _voice_error(400, "STT_NO_AUDIO")
    try:
        return await run_in_threadpool(voice.transcribe, audio)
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
    return {
        "status": "ok",
        "llm_mode": settings.llm_mode,
        "secure_mode": settings.secure_mode,
        "show_fictitious": settings.show_fictitious,
        "force_provider": settings.force_provider,
        "providers": [p.name for p in pipeline.chain()] + [template.NAME],
        "model_styles": sorted(settings.model_style_set),
        "model_timeout_seconds": settings.model_timeout_seconds,
        "model": METRICS.snapshot(),  # calls, retries, accepted, rejected by reason, per style, tokens today
        "fiches": fiches_report(),
    }


@app.exception_handler(Exception)
async def _last_resort(request: Request, exc: Exception) -> JSONResponse:
    """Second net behind pipeline.safe_turn (e.g. a failure while serialising the response)."""
    log.exception("unhandled error on %s", request.url.path)
    if request.url.path == "/assistant/chat":
        return JSONResponse(status_code=200, content={
            "session_id": "", "reply_text": template.t("apology", "fr"), "offer_ids": [], "notion_ids": [],
            "choices": [], "fictif_ids": [], "lang": "fr", "script": "latin", "provider": template.NAME})
    return JSONResponse(status_code=500, content={"status": "error"})
