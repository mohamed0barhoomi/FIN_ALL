"""What /health says about each layer: configured, reachable RIGHT NOW, and therefore live. Pull the cable and it
says so: the cloud layers are probed over the network on every /health call, the local one asks Ollama whether the
model is actually there.

A probe sends no visitor text and no key: an unauthenticated GET on the provider's base URL. Any HTTP answer (401
and 404 included) means the network path works; no answer within PROBE_TIMEOUT_SECONDS means it does not.
In secure mode the cloud layers are not probed at all: the turn would never use them.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from typing import Optional

from assistant.providers import keypool
from assistant.providers.ollama import native_base
from assistant.settings import settings

PROBE_TIMEOUT_SECONDS = 1.5
ANTHROPIC_PROBE_URL = "https://api.anthropic.com/v1/models"


def http_probe(url: str) -> tuple[bool, Optional[bytes]]:
    """(reachable, body when 200). Never raises."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, method="GET"), timeout=PROBE_TIMEOUT_SECONDS) as r:
            return True, r.read(200_000)
    except urllib.error.HTTPError:
        return True, None  # the server answered: the path is up (401 without a key is expected)
    except Exception:
        return False, None


def _ollama_has_model(body: Optional[bytes], model: str) -> bool:
    """Native GET /api/tags: {"models": [{"name": "qwen3:8b", ...}]}."""
    try:
        ids = {m.get("name") for m in json.loads(body or b"{}").get("models", [])}
    except Exception:
        return False
    return model in ids or f"{model}:latest" in ids


def layers() -> dict:
    secure = settings.secure_mode
    claude_conf = settings.llm_mode == "prod" and bool(settings.anthropic_api_key) and bool(settings.claude_model)
    groq_conf = bool(settings.groq_model) and settings.groq_key_count > 0
    ollama_conf = bool(settings.ollama_model)

    jobs = {}
    with ThreadPoolExecutor(max_workers=3) as ex:
        if claude_conf and not secure:
            jobs["claude"] = ex.submit(http_probe, ANTHROPIC_PROBE_URL)
        if groq_conf and not secure:
            jobs["groq"] = ex.submit(http_probe, settings.groq_base_url.rstrip("/") + "/models")
        if ollama_conf:
            jobs["ollama"] = ex.submit(http_probe, native_base(settings.ollama_base_url) + "/api/tags")
        probed = {k: f.result() for k, f in jobs.items()}

    def reach(name: str) -> Optional[bool]:
        return probed[name][0] if name in probed else None

    keys = keypool.health()
    # A minute-limited key still serves after a wait; only a key spent for the day is out.
    groq_key_ok = (any(k.get("state") != "day_exhausted" for k in keys.get("keys", []))
                   and not keys.get("unreachable_for_s")) if not secure else False
    ollama_model_ok = ollama_conf and "ollama" in probed and _ollama_has_model(probed["ollama"][1], settings.ollama_model)

    return {
        "claude": {"configured": claude_conf, "model": settings.claude_model if claude_conf else None,
                   "reachable": reach("claude"), "used": not secure,
                   "live": bool(claude_conf and not secure and reach("claude"))},
        "groq": {"configured": groq_conf, "model": settings.groq_model or None, "reachable": reach("groq"),
                 "key_count": settings.groq_key_count, "keys": keys, "used": not secure,
                 "live": bool(groq_conf and not secure and reach("groq") and groq_key_ok)},
        "ollama": {"configured": ollama_conf, "model": settings.ollama_model or None, "reachable": reach("ollama"),
                   "model_pulled": ollama_model_ok if ollama_conf else None,
                   "timeout_seconds": settings.local_model_timeout_seconds,
                   "live": bool(ollama_model_ok)},
        "template": {"configured": True, "live": True},
    }
