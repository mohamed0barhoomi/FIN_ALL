"""Promote the live cache to the demo's offline seed: python -m assistant.finall.promote_seed

The one manual step of the offline story: while the platform API is up, let the app capture (startup preload, or
rehearse the demo), run this, then commit data/seed/. It copies every snapshot entry of data/cache/*.json, as is
(same format, same file names, its own fetched_at), into data/seed/, and merges the learned activity -> segment
table over the seed's. Each file is written to a .tmp and renamed, so an interrupted run never leaves a half file.
Seed entries that the cache does not have are kept. Nothing in the running app ever writes to data/seed/.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from assistant.finall import client


def _atomic_write(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def promote(out=print) -> dict:
    src, dst = client.cache_dir(), client.seed_dir()
    if not src.is_dir():
        out(f"Nothing to promote: no live cache at {src}")
        return {"entries": 0, "learned": 0}
    dst.mkdir(parents=True, exist_ok=True)
    written = 0
    for f in sorted(src.glob("*.json")):
        if f.name.startswith("_"):
            continue
        try:
            e = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError) as err:
            out(f"  skipped {f.name}: unreadable ({type(err).__name__})")
            continue
        if not isinstance(e, dict) or "tool" not in e or "fetched_at" not in e:
            out(f"  skipped {f.name}: not a snapshot entry")
            continue
        state = "replaced" if (dst / f.name).exists() else "added"
        _atomic_write(dst / f.name, f.read_text(encoding="utf-8"))
        args = ", ".join(f"{k}={v}" for k, v in sorted((e.get("args") or {}).items()))
        out(f"  {state:8} {f.name}  {e['tool']}({args})  fetched_at {e['fetched_at']}")
        written += 1
    live = client._table(src)
    learned = 0
    if live:
        merged = {**client._table(dst), **live}
        _atomic_write(dst / client._LEARNED_FILE, json.dumps(merged, ensure_ascii=False, indent=0))
        learned = len(merged)
        out(f"  learned  {client._LEARNED_FILE}: {len(live)} from the cache, {learned} in the seed now")
    out(f"Promoted {written} entries from {src} to {dst}. Commit data/seed/ to ship them.")
    return {"entries": written, "learned": learned}


def main() -> int:
    promote()
    return 0


if __name__ == "__main__":
    sys.exit(main())
