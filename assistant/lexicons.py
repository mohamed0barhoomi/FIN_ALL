"""Are the two language lexicons really there? A startup check that makes a silent degradation visible.

assistant/lang/derja.py returns empty tables when data/derja_lexicon.json is missing or broken, and
assistant/lang/tunisian_lexicon.py does the same since the user's guard: both degrade, never die, and say nothing
to the visitor. That is the right rule for a turn, and the wrong one for the person running the backend: a bot
without its lexicons still answers, just worse (Arabizi and Arabic-script Derja are read through them), and nobody
notices. So: at startup (api lifespan) each lexicon is read once here, and a missing file, a file that does not
parse, or a file with zero entries is logged at ERROR with its resolved path and reported in /health as a named
degraded component. assistant/lang is not touched: this module reads the same files through the same settings.
"""

from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Optional

from assistant.settings import settings

log = logging.getLogger("assistant.lexicons")

# The tables of derja_lexicon.json that derja.py reads entries from (its loader keeps these keys).
_DERJA_TABLES = ("arabizi_to_ar", "arabizi_to_canonical", "arabic_derja_to_canonical", "phrases")

_LOCK = threading.Lock()
_LAST: Optional[dict] = None


def _count_derja(data) -> int:
    if not isinstance(data, dict):
        return 0
    return sum(len(data.get(k) or {}) for k in _DERJA_TABLES)


def _count_tunisian(data) -> int:
    return len(data.get("entries") or []) if isinstance(data, dict) else 0


def _paths() -> dict[str, tuple[Path, object]]:
    return {"derja_lexicon": (settings.derja_lexicon_file, _count_derja),
            "tunisian_lexicon": (settings.tunisian_lexicon_file, _count_tunisian)}


def _one(name: str, path: Path, count) -> dict:
    out = {"status": "ok", "path": str(path), "entries": 0, "reason": None}
    if not path.is_file():
        out.update(status="degraded", reason="file missing")
    else:
        try:
            n = count(json.loads(path.read_text(encoding="utf-8")))
        except (OSError, ValueError) as e:
            out.update(status="degraded", reason=f"unreadable: {type(e).__name__}")
        else:
            out["entries"] = n
            if n == 0:
                out.update(status="degraded", reason="zero entries")
    return out


def check() -> dict:
    """Read both lexicons, log ERROR for each degraded one (with its resolved path), keep the result for /health."""
    global _LAST
    result = {name: _one(name, path, count) for name, (path, count) in _paths().items()}
    for name, r in result.items():
        if r["status"] != "ok":
            log.error("%s DEGRADED: %s at %s. The bot still answers, but reads Arabizi / Arabic-script Derja "
                      "without it.", name, r["reason"], r["path"])
        else:
            log.info("%s: %d entries at %s", name, r["entries"], r["path"])
    with _LOCK:
        _LAST = result
    return result


def status() -> dict:
    """The last check (the startup one), or a fresh one if none ran yet (e.g. an app used without its lifespan)."""
    with _LOCK:
        last = _LAST
    return last if last is not None else check()


def degraded() -> list[str]:
    return [name for name, r in status().items() if r["status"] != "ok"]
