"""Groq key rotation, shared by the chat adapter and Groq Whisper (Groq's limits are per model and per organisation).

Ported from the user's AFI project (backend/app/marches/llm.py): the Cle state, nature_limite, the selection with a
proactive tokens-per-minute check, the short wait, the reserved pitch key and the error handling. Left out on
purpose: model discovery, tool-calling preferences, reasoning_effort, the Ollama fallback (our policy chain does it).

- GROQ_API_KEYS (comma-separated, any number) or GROQ_API_KEY. A key value never leaves this module: logs, the
  journal, /health and repr() carry its 1-based index only.
- 429: classified (nature_limite). Per minute -> the key is reusable after the delay; per day -> set aside until
  the reset. Either way the next key is tried at once.
- No network (DNS failure, connection refused, connect timeout) is NOT a key problem: every key goes through the
  same cable. The whole pool is marked unreachable for NETWORK_ASIDE_S and the call fails at once, no rotation; while
  marked, calls fail in 0 ms. The DNS lookup is bounded (DNS_TIMEOUT_S, the HTTP timeout does not cover it) and the
  connect is capped at CONNECT_TIMEOUT_S. Target (user): under 3 s from cable-out to a template reply.
- A read timeout spent the budget: the key is set aside 5 s and the call fails, no rotation. 5xx -> the key is set
  aside 5 s, next key. 401 / 403 -> an hour, next key.
- Another 4xx (bad model, file too big) is not a key problem: rotating would not help -> http_error.
- Every key busy, but one frees up within GROQ_WAIT_MAX_S and inside the request budget -> wait for it. Otherwise
  KeysUnavailable("all_keys_exhausted"): the caller moves on (chat: next provider, then the template; STT: local).
- One time budget per request: every HTTP call gets the time remaining as its timeout, rotation and waits included.
- GROQ_DEMO_KEY_INDEX reserves one key for the pitch: LLM_MODE=prod -> that key first, then the others;
  LLM_MODE=test -> it is used only once every other key is exhausted for the day (a per-minute limit on the others
  means waiting or falling back, never the pitch key).
"""

from __future__ import annotations

import logging
import re
import threading
import time
from collections import deque
from typing import Any, Callable, Optional

import httpx2
import openai

log = logging.getLogger("finall.keypool")

ATTEMPTS_PER_KEY = 3
TRANSIENT_ASIDE_S = 5.0
NETWORK_ASIDE_S = 15.0  # no network: the pool is skipped this long, then tried again (a reconnected cable is seen)
CONNECT_TIMEOUT_S = 1.5
DNS_TIMEOUT_S = 1.0
DNS_OK_CACHE_S = 60.0


def _host_resolves(host: str, timeout: float) -> bool:
    """getaddrinfo in a worker thread, bounded: with no network it can block for seconds, and the HTTP client's
    timeout does not cover it. Tests replace this function (no test resolves a name)."""
    import socket
    from concurrent.futures import ThreadPoolExecutor, TimeoutError as _Timeout

    ex = ThreadPoolExecutor(max_workers=1)
    fut = ex.submit(socket.getaddrinfo, host, 443)
    try:
        fut.result(timeout=max(0.05, timeout))
        return True
    except (_Timeout, OSError):
        return False
    finally:
        ex.shutdown(wait=False)
AUTH_ASIDE_S = 3600.0


class KeysUnavailable(Exception):
    """A clean signal, never a raw HTTP error. reason: all_keys_exhausted | timeout | http_error."""

    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason


def duration(s: Optional[str]) -> Optional[float]:
    """Groq durations: '7.66s', '2m59.56s', '1h2m3s', '120ms', or plain seconds."""
    if not s:
        return None
    try:
        return float(s)
    except ValueError:
        pass
    total, found = 0.0, False
    for n, unit in re.findall(r"([\d.]+)(ms|h|m|s)", s):
        total += float(n) * {"ms": 0.001, "h": 3600, "m": 60, "s": 1}[unit]
        found = True
    return total if found else None


def nature_limite(headers, message: str) -> tuple[str, float]:
    """A 429 -> ("day" | "minute", seconds until the key is reusable). Logic copied from the source."""
    msg = (message or "").lower()
    retry = duration(headers.get("retry-after"))
    if "per day" in msg or "(rpd)" in msg or "(tpd)" in msg or headers.get("x-ratelimit-remaining-requests") == "0":
        return "day", duration(headers.get("x-ratelimit-reset-requests")) or retry or 3600.0
    return "minute", retry or duration(headers.get("x-ratelimit-reset-tokens")) or 10.0


class Cle:
    """One key's state. The value is private and never printed."""

    def __init__(self, index: int, value: str, clock: Callable[[], float] = time.time) -> None:
        self.index, self._value, self._clock = index, value, clock
        self.available_at, self.exhausted_today = 0.0, False
        self.tokens: list[tuple[float, int]] = []  # (timestamp, tokens) over the last minute
        self.limite_tpm: Optional[int] = None  # learned from x-ratelimit-limit-tokens
        self.ok_calls = 0

    def tokens_minute(self) -> int:
        now = self._clock()
        self.tokens = [(t, n) for t, n in self.tokens if now - t < 60]
        return sum(n for _, n in self.tokens)

    def __repr__(self) -> str:  # never the value
        return f"Cle(index={self.index})"

    __str__ = __repr__


def _error_code(e) -> str:
    """Groq's machine-readable error code ("json_validate_failed"...): never the message, never a key."""
    body = getattr(e, "body", None)
    err = body.get("error", body) if isinstance(body, dict) else None
    code = err.get("code") if isinstance(err, dict) else None
    return str(code)[:60] if code else ""


def _make_client(api_key: str, base_url: str):
    from openai import OpenAI
    return OpenAI(api_key=api_key, base_url=base_url, max_retries=0)


class KeyPool:
    def __init__(self, keys: list[str], *, base_url: str, reserved: Optional[int] = None, mode: str = "test",
                 wait_max: float = 20.0, client_factory: Optional[Callable[[str, str], Any]] = None,
                 clock: Callable[[], float] = time.time, sleep: Callable[[float], None] = time.sleep) -> None:
        self._now, self._sleep = clock, sleep
        self.keys = [Cle(i + 1, v, clock) for i, v in enumerate(keys)]
        self.reserved_requested = reserved
        self.reserved = reserved if reserved and 1 <= reserved <= len(self.keys) else None  # out of range: ignored
        self.mode = "prod" if mode == "prod" else "test"
        self.wait_max = max(0.0, float(wait_max))
        self.base_url = base_url
        self._factory = client_factory or _make_client
        self._clients: dict[int, Any] = {}
        self._lock = threading.Lock()
        self.journal: deque = deque(maxlen=500)  # {"key": index, "provider", "tokens" | "error"} — never a value
        self.unreachable_until = 0.0  # no network: every call fails at once until then
        self._dns_ok_until = 0.0

    def __repr__(self) -> str:
        return f"KeyPool(keys={len(self.keys)}, reserved={self.reserved}, mode={self.mode})"

    def __len__(self) -> int:
        return len(self.keys)

    # -------------------------------------------------------------- selection

    def _client(self, c: Cle):
        if c.index not in self._clients:
            self._clients[c.index] = self._factory(c._value, self.base_url)
        return self._clients[c.index]

    def _free_at(self, c: Cle, estimate: int) -> float:
        """When this key can take the request (now if <= clock())."""
        t = c.available_at
        if c.limite_tpm and c.tokens_minute() + estimate > c.limite_tpm and c.tokens:
            t = max(t, c.tokens[0][0] + 60)  # proactive: wait until the tokens-per-minute budget frees up
        return t

    def _day_exhausted(self, c: Cle, now: float) -> bool:
        return c.exhausted_today and c.available_at > now

    def order(self) -> list[Cle]:
        """Keys in the order they may be used (the reserved pitch key: see the module docstring)."""
        demo = next((c for c in self.keys if c.index == self.reserved), None)
        if demo is None:
            return list(self.keys)
        others = [c for c in self.keys if c is not demo]
        if self.mode == "prod":
            return [demo] + others
        now = self._now()
        return others + [demo] if all(self._day_exhausted(c, now) for c in others) else others

    def _choose(self, estimate: int) -> Optional[Cle]:
        now = self._now()
        return next((c for c in self.order() if self._free_at(c, estimate) <= now), None)

    # -------------------------------------------------------------- the call

    def run(self, op: Callable[[Any, float], Any], *, timeout: float, estimate: int = 0,
            label: str = "groq", learn_tpm: bool = True) -> tuple[Any, int]:
        """op(client, remaining_seconds) must return a `with_raw_response` object. -> (parsed result, key index).
        Raises KeysUnavailable, never an HTTP error."""
        end = self._now() + max(0.0, timeout)
        if self._now() < self.unreachable_until:
            raise KeysUnavailable("unreachable", "network down: skipped without a call")  # 0 ms, cable out
        if not self._host_reachable(min(DNS_TIMEOUT_S, max(0.0, timeout))):
            self._mark_unreachable(label, "DNS lookup failed")
            raise KeysUnavailable("unreachable", "DNS lookup failed")
        for _ in range(len(self.keys) * ATTEMPTS_PER_KEY + 2):
            remaining = end - self._now()
            if remaining <= 0:
                raise KeysUnavailable("timeout", "request budget spent")
            with self._lock:
                key = self._choose(estimate)
                wake = None
                if key is None:
                    wake = min((self._free_at(c, estimate) for c in self.order() if not c.exhausted_today), default=None)
            if key is None:
                if wake is not None and wake - self._now() <= min(self.wait_max, remaining - 0.5):
                    self._sleep(max(0.0, wake - self._now()) + 0.2)
                    continue
                self._note(None, label, error="all_keys_exhausted")
                raise KeysUnavailable("all_keys_exhausted")
            try:
                # The read gets what remains of the budget; the CONNECT gets at most CONNECT_TIMEOUT_S, so a dead
                # network costs seconds, not the whole budget.
                raw = op(self._client(key), httpx2.Timeout(remaining, connect=min(CONNECT_TIMEOUT_S, remaining)))
            except openai.APITimeoutError as e:  # subclass of APIConnectionError: test it first
                if isinstance(e.__cause__, httpx2.ConnectTimeout):
                    self._mark_unreachable(label, "connect timeout")
                    raise KeysUnavailable("unreachable", "connect timeout") from None
                with self._lock:  # a slow answer: this key is set aside, the budget is spent, no rotation
                    key.available_at = self._now() + TRANSIENT_ASIDE_S
                self._note(key, label, error="read timeout")
                raise KeysUnavailable("timeout", "read timeout") from None
            except openai.APIConnectionError:
                # No network is not a key problem: every key goes through the same cable. Never rotate.
                self._mark_unreachable(label, "connection error")
                raise KeysUnavailable("unreachable", "connection error") from None
            except openai.RateLimitError as e:
                what, delay = nature_limite(e.response.headers, str(e))
                with self._lock:
                    key.exhausted_today = what == "day"
                    key.available_at = self._now() + delay
                self._note(key, label, error=f"429 {what}", delay_s=round(delay, 1))
                continue
            except openai.InternalServerError as e:  # the server's bad moment: next key
                with self._lock:
                    key.available_at = self._now() + TRANSIENT_ASIDE_S
                self._note(key, label, error=type(e).__name__)
                continue
            except (openai.AuthenticationError, openai.PermissionDeniedError) as e:  # revoked / invalid key
                with self._lock:
                    key.available_at = self._now() + AUTH_ASIDE_S
                self._note(key, label, error=str(e.status_code))
                continue
            except openai.APIStatusError as e:  # 400 / 404 / 413: the request, not the key
                code = _error_code(e)
                self._note(key, label, error=f"{e.status_code} {code}".strip())
                raise KeysUnavailable("http_error", f"HTTP {e.status_code} {code}".strip()) from None
            result = raw.parse()
            n = getattr(getattr(result, "usage", None), "total_tokens", 0) or 0
            with self._lock:
                limit = raw.headers.get("x-ratelimit-limit-tokens") if learn_tpm else None
                if limit and limit.isdigit():
                    key.limite_tpm = int(limit)
                key.exhausted_today = False  # the daily quota came back
                key.tokens.append((self._now(), n))
                key.ok_calls += 1
            self._note(key, label, tokens=n)
            return result, key.index
        self._note(None, label, error="all_keys_exhausted")
        raise KeysUnavailable("all_keys_exhausted", "too many attempts")

    def _host_reachable(self, timeout: float) -> bool:
        if self._now() < self._dns_ok_until:
            return True
        from urllib.parse import urlsplit
        host = urlsplit(self.base_url).hostname or ""
        ok = _host_resolves(host, timeout)
        if ok:
            self._dns_ok_until = self._now() + DNS_OK_CACHE_S
        return ok

    def _mark_unreachable(self, label: str, why: str) -> None:
        with self._lock:
            self.unreachable_until = self._now() + NETWORK_ASIDE_S
            self._dns_ok_until = 0.0  # look the name up again next time
        self._note(None, label, error=f"unreachable ({why}), skipped {NETWORK_ASIDE_S:.0f} s")

    def _note(self, key: Optional[Cle], label: str, **kw) -> None:
        entry = {"key": key.index if key else None, "provider": label, **kw}
        self.journal.append(entry)
        if "error" in kw:
            log.warning("groq key #%s (%s): %s%s", entry["key"] or "-", label, kw["error"],
                        f", set aside {kw['delay_s']} s" if "delay_s" in kw else "")
        else:
            log.info("groq key #%d (%s): ok, %s tokens", entry["key"], label, kw.get("tokens", 0))

    # -------------------------------------------------------------- /health

    def status(self) -> dict:
        """Indexes and counters only, never a key value."""
        now = self._now()
        with self._lock:
            keys = []
            for c in self.keys:
                if self._day_exhausted(c, now):
                    state = "day_exhausted"
                elif c.available_at > now:
                    state = "minute_limited"
                else:
                    state = "available"
                keys.append({"index": c.index, "reserved": c.index == self.reserved, "state": state,
                             "available_in_s": max(0, round(c.available_at - now)), "tokens_minute": c.tokens_minute(),
                             "limit_tpm": c.limite_tpm, "ok_calls": c.ok_calls})
            return {"count": len(self.keys), "mode": self.mode, "reserved": self.reserved,
                    "unreachable_for_s": max(0, round(self.unreachable_until - now)),
                    "reserved_invalid": self.reserved_requested is not None and self.reserved is None,
                    "order": [c.index for c in self.order()], "keys": keys}


# ------------------------------------------------------------------ the one shared instance

_POOL: Optional[KeyPool] = None
_SIGNATURE: Optional[tuple] = None
_POOL_LOCK = threading.Lock()


def get_pool() -> Optional[KeyPool]:
    """The pool shared by chat and STT, or None with no key. Never call it in secure mode (callers check first).
    Rebuilt only when the key settings change (tests); key state otherwise lives for the process."""
    global _POOL, _SIGNATURE
    from assistant.settings import settings

    keys = settings.groq_keys
    if not keys:
        return None
    sig = (tuple(keys), settings.groq_demo_index, settings.llm_mode, settings.groq_wait_max_s, settings.groq_base_url)
    with _POOL_LOCK:
        if _POOL is None or sig != _SIGNATURE:
            _POOL = KeyPool(keys, base_url=settings.groq_base_url, reserved=settings.groq_demo_index,
                            mode=settings.llm_mode, wait_max=settings.groq_wait_max_s)
            _SIGNATURE = sig
        return _POOL


def reset_pool() -> None:
    global _POOL, _SIGNATURE
    with _POOL_LOCK:
        _POOL, _SIGNATURE = None, None


def health() -> dict:
    """For /health: the key count, and per index its state. In secure mode the pool is not even built."""
    from assistant.settings import settings

    if settings.secure_mode:
        return {"count": settings.groq_key_count, "used": False}
    pool = get_pool()
    return pool.status() if pool else {"count": 0, "keys": []}
