"""FinAll settings: reads exclusively from the project's .env (pattern copied from Dalila backend/config.py)."""

from __future__ import annotations

from pathlib import Path

from pydantic import ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Modes
    llm_mode: str = "test"
    secure_mode: str = "off"
    force_provider: str = ""

    # Providers (empty strings are legitimate: "not configured")
    groq_api_key: str = ""
    groq_model: str = ""
    anthropic_api_key: str = ""
    claude_model: str = "claude-haiku-5-5"
    ollama_base_url: str = "http://127.0.0.1:11434/v1"
    ollama_model: str = ""
    daily_token_budget: int = 200000

    # Data paths
    derja_lexicon_path: str = "data/derja_lexicon.json"
    tunisian_lexicon_path: str = "data/tunisian_lexicon.json"

    @field_validator("llm_mode", "secure_mode", "derja_lexicon_path", "tunisian_lexicon_path", mode="before")
    @classmethod
    def _empty_means_default(cls, value: object, info: ValidationInfo) -> object:
        """pydantic-settings treats `KEY=` in .env as a supplied "" — map it back to the field default."""
        if isinstance(value, str) and not value.strip():
            return cls.model_fields[info.field_name].default
        return value

    @property
    def derja_lexicon_file(self) -> Path:
        p = Path(self.derja_lexicon_path)
        return p if p.is_absolute() else PROJECT_ROOT / p

    @property
    def tunisian_lexicon_file(self) -> Path:
        p = Path(self.tunisian_lexicon_path)
        return p if p.is_absolute() else PROJECT_ROOT / p


settings = Settings()
