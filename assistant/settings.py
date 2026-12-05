"""FinAll settings: reads exclusively from the project's .env (pattern copied from Dalila backend/config.py)."""

from __future__ import annotations

from pathlib import Path
from typing import Literal, Optional

from pydantic import Field, ValidationInfo, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Modes (Literal: a typo in .env fails loudly at startup instead of silently spending paid tokens)
    llm_mode: Literal["test", "prod"] = "test"
    secure_mode: bool = False  # .env keeps SECURE_MODE=off/on; pydantic parses it to bool
    force_provider: Literal["", "groq", "local", "claude", "template"] = ""

    # Providers (empty strings are legitimate: "not configured")
    # Key values never appear in repr() (repr=False), in logs or in /health: only their count and 1-based indexes.
    groq_api_keys: str = Field(default="", repr=False)  # comma-separated, any number; wins over GROQ_API_KEY
    groq_api_key: str = Field(default="", repr=False)  # single-key fallback
    groq_demo_key_index: str = ""  # 1-based index of the key reserved for the pitch; empty / out of range = none
    groq_wait_max_s: float = 20.0  # every key busy: wait this long at most for one to free up, then fall back
    groq_model: str = ""  # openai/gpt-oss-20b (llama-3.3-70b-versatile / llama-3.1-8b-instant: shut down Aug 2026)
    # gpt-oss are reasoning models: reasoning_effort is sent only when the model id contains "gpt-oss".
    groq_reasoning_effort: Literal["low", "medium", "high"] = "low"
    groq_base_url: str = "https://api.groq.com/openai/v1"
    anthropic_api_key: str = Field(default="", repr=False)
    claude_model: str = "claude-haiku-5-5"
    ollama_base_url: str = "http://127.0.0.1:11434"  # the NATIVE API root, no /v1 (providers/ollama.py)
    ollama_model: str = ""  # qwen3:8b (a qwen3:4b tag is the Thinking build: it cannot be stopped from reasoning)
    # Bounded local inference (Dalila's RTX 3050 profile): context, reply length, how long the model stays loaded.
    ollama_num_ctx: int = 2048
    ollama_num_predict: int = 192
    ollama_keep_alive: str = "30m"
    daily_token_budget: int = 200000
    model_timeout_seconds: float = 8.0  # CLOUD providers (Claude, Groq): their whole step of one turn, retry included
    # The LOCAL model (Ollama): on CPU / a small GPU it needs tens of seconds, so it gets its own budget; it is also
    # the deadline of the whole turn when Ollama is in the chain (a cloud failure first leaves it what remains).
    local_model_timeout_seconds: float = 45.0
    # Reply styles the model may write. A style left out always gets the template (e.g. drop arabizi if the
    # measurement in STATE.md shows the model cannot write it and the validator rejects it).
    model_styles: str = "fr,en,ar,arabizi"
    # Model-assisted routing when code cannot classify (pipeline / fallback.py). One line to switch it off on stage.
    model_fallback: bool = True

    # Where this assistant listens (stage 5). The platform's Django owns 8000; 8765 by default. One line in .env to change.
    api_port: int = 8765
    api_host: str = "127.0.0.1"

    # FinAll platform API (assistant/finall/client.py): product, company and agency facts come ONLY from it.
    finall_api_base: str = "http://localhost:8000/api/tools/"  # Django: keep the trailing slash
    finall_timeout_seconds: float = 10.0  # per attempt; one retry, then the on-disk snapshot answers
    finall_cache_dir: str = "data/cache"  # the LIVE cache: machine-local, written at runtime, git-ignored
    # The demo's offline SEED: tracked in git, same format, read after the cache, never written by the app
    # (only `python -m assistant.finall.promote_seed` writes it).
    finall_seed_dir: str = "data/seed"
    # Comma-separated: the governorates the demo uses. Their agencies, and the recommendations of every
    # FINALL_CACHE_PROFILES profile in them (8 categories, with and without the micro filter), are preloaded.
    finall_cache_governorates: str = "Kairouan,Sousse"
    # "activity:income_frequency" pairs separated by ";" (the demo's visitors).
    finall_cache_profiles: str = "agricultrice:seasonal"
    finall_prefetch: bool = True  # fetch the snapshot in the background at startup

    # Fiches: sample fiches ("fictif": true) are shown while true. Flip to false once the real fiches are in.
    show_fictitious: bool = True

    # Data paths
    derja_lexicon_path: str = "data/derja_lexicon.json"
    tunisian_lexicon_path: str = "data/tunisian_lexicon.json"
    unanswered_log_path: str = "logs/unanswered.jsonl"  # scrubbed by guard/pii.py; logs/ is git-ignored
    usage_log_path: str = "logs/usage.jsonl"  # one row per model call: provider, model, tokens, latency, outcome

    # API
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Voice. STT: groq_whisper (default; whisper-large-v3 on Groq, needs a Groq key) or faster_whisper (local).
    # Secure mode, a missing key, or Groq unreachable / 429 -> local faster-whisper whatever this says.
    stt_provider: Literal["groq_whisper", "faster_whisper"] = "groq_whisper"
    groq_stt_model: str = "whisper-large-v3"  # whisper-large-v3-turbo if latency hurts
    groq_stt_prompt: bool = True  # send a short finance vocabulary prompt with the language (T1.1)
    stt_timeout_seconds: float = 15.0
    # Local faster-whisper, the FALLBACK (secure mode, no network, Groq down): it can afford to be slower and more
    # accurate than Dalila's primary path, hence beam 5 (Dalila ships 1). Changed in .env, applied on restart.
    whisper_model: str = "small"
    whisper_model_tn: str = ""  # optional Derja-tuned CTranslate2 model, used when the language is locked to "ar"
    whisper_device: str = "cpu"
    whisper_compute_type: str = "int8"
    whisper_beam_size: int = 5  # clamped to 1..5 where it is used
    whisper_word_timestamps: bool = False  # our code reads segment scores, never words: 0.3-0.5 s for nothing
    whisper_prompt: bool = True  # finance vocabulary initial_prompt on the local path, guarded by the anti-echo retry
    whisper_second_pass: bool = True  # auto language only: one re-decode in the runner-up language if pass 1 is poor
    whisper_retry_budget_seconds: float = 5.0
    # Load faster-whisper in the background at startup (off = load on the first local transcription)
    stt_warmup: bool = True

    @field_validator(
        "llm_mode", "secure_mode", "force_provider", "api_port", "api_host",
        "ollama_base_url", "claude_model", "daily_token_budget",
        "groq_base_url", "model_timeout_seconds", "model_fallback", "local_model_timeout_seconds", "groq_reasoning_effort",
        "ollama_num_ctx", "ollama_num_predict", "ollama_keep_alive", "model_styles", "usage_log_path",
        "derja_lexicon_path", "tunisian_lexicon_path",
        "finall_api_base", "finall_timeout_seconds", "finall_cache_dir", "finall_seed_dir", "finall_cache_governorates", "finall_cache_profiles", "finall_prefetch",
        "show_fictitious", "unanswered_log_path", "cors_origins", "stt_warmup",
        "stt_provider", "groq_stt_model", "stt_timeout_seconds", "groq_wait_max_s", "groq_stt_prompt",
        "whisper_model", "whisper_model_tn", "whisper_device", "whisper_compute_type", "whisper_beam_size",
        "whisper_word_timestamps", "whisper_second_pass", "whisper_retry_budget_seconds", "whisper_prompt",
        mode="before",
    )
    @classmethod
    def _empty_means_default(cls, value: object, info: ValidationInfo) -> object:
        """Strip, and map `KEY=` (pydantic-settings reads it as a supplied "") back to the field default."""
        if isinstance(value, str):
            value = value.strip()
            if not value:
                return cls.model_fields[info.field_name].default
        return value

    @model_validator(mode="after")
    def _no_claude_key_in_test_mode(self) -> "Settings":
        """SPEC: in test mode the Claude key is not loaded at all, so a router bug can never spend paid tokens."""
        if self.llm_mode == "test":
            self.anthropic_api_key = ""
        return self

    @property
    def groq_keys(self) -> list[str]:
        """GROQ_API_KEYS first, then GROQ_API_KEY. The values: only keypool.py reads this."""
        raw = self.groq_api_keys if self.groq_api_keys.strip() else self.groq_api_key
        return [k.strip() for k in raw.split(",") if k.strip()]

    @property
    def groq_key_count(self) -> int:
        return len(self.groq_keys)

    @property
    def groq_demo_index(self) -> Optional[int]:
        v = (self.groq_demo_key_index or "").strip()
        return int(v) if v.isdigit() else None

    @property
    def derja_lexicon_file(self) -> Path:
        p = Path(self.derja_lexicon_path)
        return p if p.is_absolute() else PROJECT_ROOT / p

    @property
    def tunisian_lexicon_file(self) -> Path:
        p = Path(self.tunisian_lexicon_path)
        return p if p.is_absolute() else PROJECT_ROOT / p

    @property
    def unanswered_log_file(self) -> Path:
        p = Path(self.unanswered_log_path)
        return p if p.is_absolute() else PROJECT_ROOT / p

    @property
    def usage_log_file(self) -> Path:
        p = Path(self.usage_log_path)
        return p if p.is_absolute() else PROJECT_ROOT / p

    @property
    def model_style_set(self) -> frozenset[str]:
        return frozenset(s.strip() for s in self.model_styles.split(",") if s.strip())

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
