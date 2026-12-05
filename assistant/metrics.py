"""Model observability: what the model step actually did. Without it, a validator that rejects everything is
invisible (every rejection falls back to the template, and the demo looks the same).

- counters: model calls (every HTTP attempt), accepted replies, rejections by reason, per reply style;
- usage log: one JSONL row per call (provider, model, prompt/completion tokens, latency, outcome) under logs/
  (git-ignored). Phase 5's budget guard reads tokens_today().

Counters are in memory: they restart with the server (GET /health shows them).
"""

from __future__ import annotations

import json
import logging
import threading
from collections import Counter
from datetime import date, datetime, timezone
from typing import Optional

from assistant.settings import settings

log = logging.getLogger("finall.metrics")

# Rejection reasons, in the order the turn can meet them. "transport" and "http_error" are the network failures
# that are not a timeout or a 429; "not_configured" never reaches a counter (no provider means no call).
REASONS = ("invalid_json", "bad_id", "unknown_number", "wrong_script", "commitment_wording",
           "timeout", "rate_limit", "transport", "http_error", "all_keys_exhausted",
           "pressure_wording", "reasoning_only", "unreachable", "too_long", "price_claim")
# The routing fallback (fallback.py). `rejected_<reason>` keys appear as they happen.
FALLBACK_OUTCOMES = ("fired", "resolved", "unclear_family", "unclear", "failed")


class Metrics:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self.calls = 0
            self.retries = 0
            self.accepted = 0
            self.rejected: Counter[str] = Counter()
            self.by_style: dict[str, Counter[str]] = {}
            self._tokens: dict[str, list[int]] = {}
            # The routing fallback, its own counters: how often it fires, and what came of it.
            self.fallback: Counter[str] = Counter()

    # ------------------------------------------------------------------ recording

    def call(self, *, provider: str, model: str, prompt_tokens: int, completion_tokens: int,
             latency_ms: int, outcome: str, style: str, key: Optional[int] = None) -> None:
        with self._lock:
            self.calls += 1
            day = self._tokens.setdefault(date.today().isoformat(), [0, 0])
            day[0] += prompt_tokens
            day[1] += completion_tokens
        row = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "provider": provider, "model": model,
               "style": style, "prompt_tokens": prompt_tokens, "completion_tokens": completion_tokens,
               "latency_ms": latency_ms, "outcome": outcome, "key": key}  # key: the 1-based index, never a value
        try:
            path = settings.usage_log_file
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(row) + "\n")
        except Exception:
            log.exception("usage log write failed")  # logging never fails a turn

    def retry(self) -> None:
        with self._lock:
            self.retries += 1

    def accept(self, style: str) -> None:
        with self._lock:
            self.accepted += 1
            self.by_style.setdefault(style, Counter())["accepted"] += 1

    def reject(self, style: str, reason: str) -> None:
        with self._lock:
            self.rejected[reason] += 1
            self.by_style.setdefault(style, Counter())[reason] += 1

    def fallback_event(self, outcome: str) -> None:
        """FALLBACK_OUTCOMES: fired, then one of resolved / unclear_family / unclear / rejected_<reason> / failed."""
        with self._lock:
            self.fallback[outcome] += 1

    # ------------------------------------------------------------------ reading

    def tokens_today(self) -> int:
        with self._lock:
            p, c = self._tokens.get(date.today().isoformat(), [0, 0])
            return p + c

    def snapshot(self) -> dict:
        with self._lock:
            return {"calls": self.calls, "retries": self.retries, "accepted": self.accepted,
                    "rejected": {r: self.rejected.get(r, 0) for r in REASONS},
                    "by_style": {s: dict(c) for s, c in sorted(self.by_style.items())},
                    "tokens_today": sum(self._tokens.get(date.today().isoformat(), [0, 0])),
                    "fallback": {k: self.fallback.get(k, 0) for k in FALLBACK_OUTCOMES}
                    | {k: v for k, v in self.fallback.items() if k not in FALLBACK_OUTCOMES}}

    def summary_line(self) -> str:
        s = self.snapshot()
        rej = ", ".join(f"{r}={n}" for r, n in s["rejected"].items() if n) or "none"
        return (f"model step: {s['calls']} call(s), {s['retries']} retry(ies), {s['accepted']} accepted, "
                f"rejected: {rej}, tokens today: {s['tokens_today']}")


METRICS = Metrics()
