"""Groq: the OpenAI-compatible protocol (Ollama uses its native API instead: providers/ollama.py).

Written against the installed SDK (openai 3.63.0, checked with inspect): OpenAI(api_key, base_url, max_retries)
and chat.completions.create(model, messages, response_format, temperature, max_completion_tokens, timeout).
The SDK's own retries are off (max_retries=0): generation.py owns the retry policy, and a 429 must not be
retried immediately.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Optional

import openai
from openai import OpenAI

from assistant.providers.base import Completion, ProviderError
from assistant.providers.keypool import KeyPool, KeysUnavailable, get_pool
from assistant.settings import settings

MAX_COMPLETION_TOKENS = 160  # three short sentences + JSON; gpt-oss counts its reasoning here too


def response_format(schema: Optional[dict]) -> dict:
    """json_object for the reply; a strict json_schema when the caller constrains the fields (routing fallback)."""
    if schema is None:
        return {"type": "json_object"}
    return {"type": "json_schema", "json_schema": {"name": "routage", "schema": schema, "strict": True}}


# gpt-oss spends part of max_completion_tokens on its reasoning BEFORE the answer: with 160 in all, a real prompt
# (~3,300 characters) used it all on reasoning, the JSON came out empty and Groq answered 400 json_validate_failed.
# The ANSWER stays capped at MAX_COMPLETION_TOKENS (prompt + length check); reasoning gets its own room on top.
REASONING_ALLOWANCE = 640


def completion_tokens(model: str) -> int:
    return MAX_COMPLETION_TOKENS + (REASONING_ALLOWANCE if "gpt-oss" in (model or "").lower() else 0)


def reasoning_kwargs(model: str) -> dict:
    """gpt-oss models reason: keep it short (GROQ_REASONING_EFFORT). Sent ONLY to a gpt-oss id: other models refuse
    it (Ollama answers 400 "does not support thinking")."""
    return {"reasoning_effort": settings.groq_reasoning_effort} if "gpt-oss" in (model or "").lower() else {}


class OpenAICompatProvider:
    def __init__(self, name: str, base_url: str, api_key: str, model: str) -> None:
        self.name = name
        self.model = model
        self._client = OpenAI(api_key=api_key, base_url=base_url, max_retries=0)

    def complete(self, system: str, user: str, timeout: float, schema: Optional[dict] = None) -> Completion:
        try:
            r = self._client.chat.completions.create(
                model=self.model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                response_format=response_format(schema),
                temperature=0.2,
                max_completion_tokens=completion_tokens(self.model),
                timeout=timeout,
                **reasoning_kwargs(self.model),
            )
        except openai.RateLimitError as e:  # 429: a normal fallback, not an error
            raise ProviderError("rate_limit", str(e)[:200]) from e
        except openai.APITimeoutError as e:  # subclass of APIConnectionError: test it first
            raise ProviderError("timeout", str(e)[:200]) from e
        except openai.APIConnectionError as e:
            raise ProviderError("transport", str(e)[:200]) from e
        except openai.APIStatusError as e:
            # 5xx is the server's bad moment (retryable); 4xx (bad key, unknown model) will not get better.
            raise ProviderError("transport" if e.status_code >= 500 else "http_error",
                                f"HTTP {e.status_code}: {str(e)[:200]}") from e
        text = (r.choices[0].message.content or "") if r.choices else ""
        usage = r.usage
        return Completion(text=text, prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
                          completion_tokens=getattr(usage, "completion_tokens", 0) or 0)


class GroqPoolProvider:
    """Groq chat through the shared key pool (keypool.py): rotation, waits and the request budget live there.
    Every failure comes out as a ProviderError reason, never a raw HTTP error."""

    name = "groq"

    def __init__(self, pool: KeyPool, model: str) -> None:
        self.pool, self.model = pool, model

    def complete(self, system: str, user: str, timeout: float, schema: Optional[dict] = None) -> Completion:
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        estimate = (len(system) + len(user)) // 3 + completion_tokens(self.model)

        def op(client, remaining):
            return client.chat.completions.with_raw_response.create(
                model=self.model, messages=messages, response_format=response_format(schema),
                temperature=0.2, max_completion_tokens=completion_tokens(self.model), timeout=remaining,
                **reasoning_kwargs(self.model))

        try:
            r, key = self.pool.run(op, timeout=timeout, estimate=estimate, label="groq")
        except KeysUnavailable as e:
            raise ProviderError(e.reason, str(e)) from None
        text = (r.choices[0].message.content or "") if r.choices else ""
        usage = r.usage
        return Completion(text=text, prompt_tokens=getattr(usage, "prompt_tokens", 0) or 0,
                          completion_tokens=getattr(usage, "completion_tokens", 0) or 0, key_index=key)


@lru_cache(maxsize=4)
def _groq(pool: KeyPool, model: str) -> GroqPoolProvider:
    return GroqPoolProvider(pool, model)


def groq_provider() -> Optional[GroqPoolProvider]:
    """The Groq provider, or None while no key (GROQ_API_KEYS / GROQ_API_KEY) or no GROQ_MODEL is set."""
    if not settings.groq_model:
        return None
    pool = get_pool()
    return _groq(pool, settings.groq_model) if pool else None

