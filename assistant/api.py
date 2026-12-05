"""FastAPI routes (SPEC "API contract").

    .\\.venv\\Scripts\\python.exe -m uvicorn assistant.api:app --reload --port 8000
"""

from __future__ import annotations

import logging

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from assistant import pipeline
from assistant.knowledge.store import fiches_report
from assistant.metrics import METRICS
from assistant.pipeline import ChatRequest, ChatResponse
from assistant.providers import template
from assistant.settings import settings

log = logging.getLogger("finall.api")

app = FastAPI(title="FinAll — assistant d'inclusion financière", version="0.4.0")
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origin_list, allow_methods=["GET", "POST"],
                   allow_headers=["*"])


@app.post("/assistant/chat", response_model=ChatResponse)
def chat(req: ChatRequest) -> ChatResponse:
    return pipeline.safe_turn(req)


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
