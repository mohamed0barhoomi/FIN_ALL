"""Groq (and, in Phase 5, Ollama): the same OpenAI-compatible protocol behind a different base URL.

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
from assistant.settings import settings

MAX_COMPLETION_TOKENS = 400


class OpenAICompatProvider:
    def __init__(self, name: str, base_url: str, api_key: str, model: str) -> None:
        self.name = name
        self.model = model
        self._client = OpenAI(api_key=api_key, base_url=base_url, max_retries=0)

    def complete(self, system: str, user: str, timeout: float) -> Completion:
        try:
            r = self._client.chat.completions.create(
                model=self.model,
                messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
                response_format={"type": "json_object"},
                temperature=0.2,
                max_completion_tokens=MAX_COMPLETION_TOKENS,
                timeout=timeout,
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


@lru_cache(maxsize=4)
def _groq(api_key: str, model: str, base_url: str) -> OpenAICompatProvider:
    return OpenAICompatProvider("groq", base_url, api_key, model)


def groq_provider() -> Optional[OpenAICompatProvider]:
    """The Groq provider, or None while GROQ_API_KEY / GROQ_MODEL are not both filled."""
    if not (settings.groq_api_key and settings.groq_model):
        return None
    return _groq(settings.groq_api_key, settings.groq_model, settings.groq_base_url)
