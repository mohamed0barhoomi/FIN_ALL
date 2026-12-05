"""The provider interface. A provider only turns (system prompt, user prompt) into raw text plus token usage.

It decides nothing: which fiches are shown, the ids, the sources, the disclaimer and the buttons are all
code (assistant/generation.py and providers/template.py). Parsing, validation, retries and counters live in
generation.py, so a new provider (Ollama in Phase 5, Claude in Phase 7) is only this one method.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Protocol

from pydantic import BaseModel, ConfigDict, Field


class ProviderError(Exception):
    """A call that produced no usable text. `reason` is one of metrics.REASONS (timeout, rate_limit, transport,
    http_error)."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason


@dataclass
class Completion:
    text: str
    prompt_tokens: int = 0
    completion_tokens: int = 0
    key_index: Optional[int] = None  # which Groq key served it (1-based), for the usage log; never the value


class Provider(Protocol):
    name: str
    model: str

    def complete(self, system: str, user: str, timeout: float, schema: Optional[dict] = None) -> Completion:
        """Raise ProviderError on any failure. Must never retry by itself (generation.py owns the retry policy).
        `schema`: a JSON schema the output must follow (the routing fallback); None -> any JSON object."""
        ...


class ModelOutput(BaseModel):
    """The only JSON the model may return (SPEC "Model output and validator")."""

    model_config = ConfigDict(extra="ignore")

    reply_text: str = Field(min_length=1)
    offer_ids: list[str] = Field(default_factory=list)
    notion_ids: list[str] = Field(default_factory=list)
