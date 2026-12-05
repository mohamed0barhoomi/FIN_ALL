"""Claude through the native Anthropic SDK: the same Provider interface and the same JSON contract as Groq / Ollama.

Written against the installed SDK (anthropic 2.17.0, checked with inspect): Anthropic(api_key, max_retries) and
messages.create(model, max_tokens, system, messages, timeout). No response_format in this API: the system prompt
already demands the JSON object, generation._parse tolerates a fenced block, and the validator rejects the rest.
The SDK's own retries are off (max_retries=0): generation.py owns the retry policy.

The key is loaded only when LLM_MODE=prod (settings blanks it in test mode), and claude_provider() checks the mode
before constructing anything, so a test run can never build this client, let alone spend paid tokens.

The SDK is imported lazily, inside the provider: `import anthropic` costs about 7 s on this machine, paid only by a
process that actually builds Claude (LLM_MODE=prod with a key), never by test mode or the test suite.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Optional

from assistant.providers.base import Completion, ProviderError
from assistant.providers.openai_compat import MAX_COMPLETION_TOKENS
from assistant.settings import settings


class ClaudeProvider:
    name = "claude"

    def __init__(self, api_key: str, model: str) -> None:
        from anthropic import Anthropic

        self.model = model
        self._client = Anthropic(api_key=api_key, max_retries=0)

    def complete(self, system: str, user: str, timeout: float, schema: Optional[dict] = None) -> Completion:
        import anthropic

        extra = {"output_config": {"format": {"type": "json_schema", "schema": schema}}} if schema is not None else {}
        try:
            r = self._client.messages.create(
                model=self.model,
                max_tokens=MAX_COMPLETION_TOKENS,
                system=system,
                messages=[{"role": "user", "content": user}],
                timeout=timeout,
                **extra,
            )
        except anthropic.RateLimitError as e:  # 429: a normal fallback, not an error
            raise ProviderError("rate_limit", str(e)[:200]) from e
        except anthropic.APITimeoutError as e:  # subclass of APIConnectionError: test it first
            raise ProviderError("timeout", str(e)[:200]) from e
        except anthropic.APIConnectionError as e:
            raise ProviderError("transport", str(e)[:200]) from e
        except anthropic.APIStatusError as e:
            # 5xx and 529 (overloaded) are the server's bad moment; 4xx (bad key, unknown model) will not get better.
            raise ProviderError("transport" if e.status_code >= 500 else "http_error",
                                f"HTTP {e.status_code}: {str(e)[:200]}") from e
        text = "".join(getattr(b, "text", "") for b in (r.content or []) if getattr(b, "type", "") == "text")
        usage = r.usage
        return Completion(text=text, prompt_tokens=getattr(usage, "input_tokens", 0) or 0,
                          completion_tokens=getattr(usage, "output_tokens", 0) or 0)


@lru_cache(maxsize=2)
def _claude(api_key: str, model: str) -> ClaudeProvider:
    return ClaudeProvider(api_key, model)


def claude_provider() -> Optional[ClaudeProvider]:
    """Claude, or None unless LLM_MODE=prod with a key and CLAUDE_MODEL. The mode is checked FIRST: in test mode
    nothing is constructed, even if a key somehow reached the settings."""
    if settings.llm_mode != "prod" or not settings.anthropic_api_key or not settings.claude_model:
        return None
    return _claude(settings.anthropic_api_key, settings.claude_model)
