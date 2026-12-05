"""Ollama through its NATIVE API (POST {base}/api/chat, think=false), not the OpenAI-compatible /v1.

qwen3 is a thinking model. The /v1 endpoint has no `think` parameter, so this is a deliberate departure from "one
adapter, different base URL": correctness wins. The five mechanisms are ported from Dalila
(D:\\dev\\hackatons\\agentic_ai_AFI\\backend\\services\\router.py, lines 40-130 and ~340-400), adapted to our Provider:

a) /api/chat with think=false;
b) apply_no_think_prompt: qwen3's official "/no_think" appended to the system prompt, for qwen3 models, on THIS
   call only (the Groq system prompt stays byte-identical, so its prompt caching keeps working);
c) strip_thinking: <think>...</think> removed, an unterminated opening block handled, and "" when the reply is
   nothing but chain-of-thought (tagged or leaked as plain text). That case raises ProviderError("reasoning_only")
   instead of handing chain-of-thought to the parser and validator; it is not retried, the next layer answers;
d) uses_raw_nothink_generate: builds whose chat template hardcodes "<think>\\n" (Ollama's qwen3:4b, the
   Thinking-2507 build) go through raw /api/generate with a pre-closed <think></think> block. Dalila's warning:
   thinking-only builds ignore think=false, /no_think and closed blocks alike; strip_thinking is the last net;
e) bounded options as settings, Dalila's defaults: num_ctx 2048, num_predict 192, keep_alive "30m".

Our addition: format="json", the native equivalent of the response_format json_object Groq gets (same JSON contract).
Never sends reasoning_effort: Ollama answers 400 "does not support thinking".
No key. The call runs on runtime.CHAT_POOL (providers/local.py) with LOCAL_MODEL_TIMEOUT_SECONDS.
"""

from __future__ import annotations

import re
from functools import lru_cache
from typing import Optional

import httpx2

from assistant.providers.base import Completion, ProviderError
from assistant.settings import settings

TEMPERATURE = 0.2


def native_base(url: str) -> str:
    """The native API root. A stale OLLAMA_BASE_URL ending in /v1 (the old OpenAI-compatible setting) still works."""
    url = (url or "").rstrip("/")
    return url[:-3] if url.endswith("/v1") else url


def apply_no_think_prompt(model: str, system: str) -> str:
    """Append Qwen3's official /no_think directive so the model never emits chain-of-thought in content."""
    if "qwen3" in (model or "").lower() and "/no_think" not in (system or ""):
        return f"{system}\n/no_think"
    return system


def uses_raw_nothink_generate(model: str) -> bool:
    """Ollama's qwen3:4b (2507 Thinking) chat template hardcodes `<think>\\n`: raw /api/generate, closed block."""
    low = (model or "").lower()
    return "qwen3:4b" in low and "instruct" not in low


def build_qwen3_raw_prompt(system: str, user: str) -> str:
    """ChatML with the thinking block already closed, so generation starts on the answer."""
    return (f"<|im_start|>system\n{system}<|im_end|>\n"
            f"<|im_start|>user\n{user}<|im_end|>\n"
            f"<|im_start|>assistant\n<think>\n\n</think>\n")


# Chain-of-thought leaked as plain text, without tags (Dalila's _REASONING_LEAK_RE, unchanged).
_REASONING_LEAK_RE = re.compile(
    r"^\s*(?:okay|ok|alright|hmm+|so|well)[,.!]?\s+(?:so\s+)?(?:the\s+user|i\s+need|let\s+me|let'?s|first)"
    r"|^\s*(?:let\s+me\s+think|first,?\s+i\s+need|the\s+user\s+(?:wants|is\s+asking|asked))"
    r"|\bthe\s+user\s+wants\s+me\s+to\b|\bwait,\s+the\s+(?:user|instruction)\b",
    re.I,
)


def strip_thinking(content: str) -> str:
    """Drop <think> blocks and an unterminated opening one; '' when what is left is chain-of-thought."""
    text = re.sub(r"<think>.*?</think>", "", content or "", flags=re.S | re.I)
    text = re.sub(r"^.*?</think>", "", text, flags=re.S | re.I)  # the opening tag was in the template, not the reply
    text = re.sub(r"<think>.*$", "", text, flags=re.S | re.I).strip()  # opened and never closed: all reasoning
    if not text or _REASONING_LEAK_RE.search(text[:400]):
        return ""
    return text


class OllamaProvider:
    name = "ollama"
    local = True  # pipeline._generate: the local budget, not the cloud one

    def __init__(self, base_url: str, model: str, *, num_ctx: int, num_predict: int, keep_alive: str,
                 transport=None) -> None:
        self.base, self.model = native_base(base_url), model
        self.options = {"temperature": TEMPERATURE, "num_ctx": num_ctx, "num_predict": num_predict}
        self.keep_alive = keep_alive
        self._client = httpx2.Client(transport=transport) if transport is not None else httpx2.Client()

    def _payload(self, system: str, user: str, schema: Optional[dict] = None) -> tuple[str, dict]:
        fmt = schema if schema is not None else "json"  # Ollama's `format` takes a JSON schema too
        if uses_raw_nothink_generate(self.model):
            return "/api/generate", {
                "model": self.model, "prompt": build_qwen3_raw_prompt(system, user), "raw": True, "stream": False,
                "format": fmt, "keep_alive": self.keep_alive,
                "options": {**self.options, "stop": ["<|im_end|>", "<|im_start|>"]}}
        return "/api/chat", {
            "model": self.model, "stream": False, "think": False, "format": fmt, "keep_alive": self.keep_alive,
            "messages": [{"role": "system", "content": apply_no_think_prompt(self.model, system)},
                         {"role": "user", "content": user}],
            "options": self.options}

    def complete(self, system: str, user: str, timeout: float, schema: Optional[dict] = None) -> Completion:
        path, payload = self._payload(system, user, schema)
        try:
            r = self._client.post(self.base + path, json=payload, timeout=timeout)
        except httpx2.TimeoutException as e:
            raise ProviderError("timeout", str(e)[:200]) from e
        except httpx2.TransportError as e:  # Ollama not running, connection refused
            raise ProviderError("transport", str(e)[:200]) from e
        if r.status_code != 200:
            # 5xx: the server's bad moment; 4xx (unknown model, bad option) will not get better.
            raise ProviderError("transport" if r.status_code >= 500 else "http_error",
                                f"HTTP {r.status_code}: {r.text[:200]}")
        try:
            data = r.json()
        except ValueError as e:
            raise ProviderError("transport", "Ollama returned non-JSON") from e
        raw = data.get("response") if path == "/api/generate" else (data.get("message") or {}).get("content")
        text = strip_thinking(raw or "")
        if not text:
            raise ProviderError("reasoning_only", f"{self.model} returned only chain-of-thought")
        return Completion(text=text, prompt_tokens=int(data.get("prompt_eval_count") or 0),
                          completion_tokens=int(data.get("eval_count") or 0))


    def warm(self, timeout: float = 120.0) -> bool:
        """Load the model now (an empty generate with keep_alive), so its ~10 s cold start never lands on a visitor."""
        try:
            r = self._client.post(self.base + "/api/generate", json={"model": self.model, "keep_alive": self.keep_alive},
                                  timeout=timeout)
            return r.status_code == 200
        except httpx2.HTTPError:
            return False


def warm_in_background() -> None:
    """At startup when SECURE_MODE=on (api lifespan), like STT_WARMUP: secure turns go to the local model first."""
    import logging
    import threading
    import time as _time

    p = ollama_provider()
    if p is None:
        return
    log = logging.getLogger("finall.ollama")

    def run():
        t0 = _time.monotonic()
        ok = p.inner.warm()
        log.info("ollama warm-up (%s): %s in %.1f s", p.model, "ok" if ok else "FAILED", _time.monotonic() - t0)
    threading.Thread(target=run, name="ollama-warmup", daemon=True).start()


@lru_cache(maxsize=4)
def _ollama(base_url: str, model: str, num_ctx: int, num_predict: int, keep_alive: str) -> OllamaProvider:
    return OllamaProvider(base_url, model, num_ctx=num_ctx, num_predict=num_predict, keep_alive=keep_alive)


def ollama_provider():
    """The local model behind runtime.CHAT_POOL, or None while OLLAMA_MODEL is empty (as Groq without GROQ_MODEL)."""
    if not settings.ollama_model:
        return None
    from assistant.providers.local import PooledProvider
    return PooledProvider(_ollama(settings.ollama_base_url, settings.ollama_model, settings.ollama_num_ctx,
                                  settings.ollama_num_predict, settings.ollama_keep_alive))
