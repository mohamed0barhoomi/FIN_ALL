"""Client for the FinAll platform's chatbot tools API (CHATBOT_API_CONTRAT_YASSINE.md), read tools only.

The API is the only door to product, company and agency facts: never their database, their JSON files or
data/assurance/* (the unconfirmed leads in data/assurance/ajouts/ are not in the API and must never appear).
get_or_create_client and create_contact_request are NOT implemented: they write a phone number and need consent.

Envelope: every answer is {"ok": true, "data": ...} or {"ok": false, "error": {"code", "message"}}. An ok:false is
data the pipeline handles, never an exception: it comes back as Result(ok=False, error=...).

Availability: FINALL_TIMEOUT_SECONDS (10) per attempt, one retry, then "unavailable". A refused or timed-out
CONNECTION is not retried and marks the API unreachable for UNREACHABLE_S: the next calls go straight to the
snapshot instead of waiting again (same rule as the Groq pool: cable out must not cost 20 s per turn).

The snapshot (data/cache/, git-ignored): at startup, prefetch() stores get_reference_values, every micro-insurance
product (list and full detail), the agencies of FINALL_CACHE_GOVERNORATES and, for each FINALL_CACHE_PROFILES
profile in those governorates, recommend_products for the 8 categories with and without the micro filter.
recommend_products is keyed on the platform's derived SEGMENT, never on the activity string (see below). Every successful live answer is also
written through, so a rehearsal while online leaves the demo's exact calls on disk. When the API fails, the same
call is read from the snapshot (exact arguments first, then a derivation that only FILTERS cached data, never ranks
it: an agency list by governorate, a product by id) and the Result says source="cache" with its timestamp so the
reply can say the data is a local snapshot.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import threading
import time
import unicodedata
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Literal, Optional
from urllib.parse import quote

import httpx2

from assistant.settings import PROJECT_ROOT, settings

log = logging.getLogger("finall.api")

CONNECT_TIMEOUT_S = 1.5
UNREACHABLE_S = 15.0
AGENCY_SNAPSHOT_LIMIT = 100

Source = Literal["live", "cache", "none"]


@dataclass
class Result:
    ok: bool
    data: Any = None
    error: Optional[dict] = None  # {"code": ..., "message": ...}; code "unavailable" when neither API nor cache
    source: Source = "live"
    cached_at: Optional[str] = None  # ISO time of the snapshot when source == "cache"
    cache_match: Optional[str] = None  # "exact" | "nearest" (recommend_products: nearest cached profile)

    @property
    def code(self) -> Optional[str]:
        return (self.error or {}).get("code")


@dataclass
class _State:
    api_answered: Optional[bool] = None  # None: never called yet
    last_call_at: Optional[str] = None
    last_error: Optional[str] = None
    unreachable_until: float = 0.0
    prefetch: dict = field(default_factory=dict)


STATE = _State()
_LOCK = threading.Lock()


class _Unavailable(Exception):
    pass


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _fold(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", (s or "").casefold()) if not unicodedata.combining(c))


# ------------------------------------------------------------------ the snapshot on disk

def cache_dir() -> Path:
    p = Path(settings.finall_cache_dir)
    return p if p.is_absolute() else PROJECT_ROOT / p


def seed_dir() -> Path:
    """data/seed/: the demo's captured offline seed (tracked). Read after the live cache; the app never writes it."""
    p = Path(settings.finall_seed_dir)
    return p if p.is_absolute() else PROJECT_ROOT / p


Origin = Literal["cache", "seed"]


def _key(tool: str, args: dict) -> str:
    canon = json.dumps(args, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return f"{tool}-{hashlib.sha1(canon.encode('utf-8')).hexdigest()[:16]}"


def _write(tool: str, args: dict, data: Any) -> None:
    try:
        d = cache_dir()
        d.mkdir(parents=True, exist_ok=True)
        tmp = d / (_key(tool, args) + ".tmp")
        tmp.write_text(json.dumps({"tool": tool, "args": args, "fetched_at": _now_iso(), "data": data},
                                  ensure_ascii=False), encoding="utf-8")
        tmp.replace(d / (_key(tool, args) + ".json"))
    except OSError as e:  # a full disk must never break a turn
        log.warning("finall cache write failed: %s", e)


def _dir_entries(d: Path, origin: Origin, tool: Optional[str]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    if not d.is_dir():
        return out
    for f in sorted(d.glob("*.json")):
        if f.name.startswith("_"):
            continue  # the learned activity -> segment table, not a snapshot entry
        try:
            e = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(e, dict) and (tool is None or e.get("tool") == tool):
            e["_origin"] = origin  # in memory only: where this entry was read from
            out[f.name] = e
    return out


def _entries(tool: Optional[str] = None) -> list[dict]:
    """The live cache merged over the seed: the same key in both -> the cache entry (fresher by definition).
    Cache entries come first, so a derivation that takes the first match prefers them too."""
    cache = _dir_entries(cache_dir(), "cache", tool)
    seed = _dir_entries(seed_dir(), "seed", tool)
    return list(cache.values()) + [e for name, e in seed.items() if name not in cache]


def _read(tool: str, args: dict) -> Optional[dict]:
    """The exact entry: live cache first, then the seed."""
    name = _key(tool, args) + ".json"
    for d, origin in ((cache_dir(), "cache"), (seed_dir(), "seed")):
        try:
            e = json.loads((d / name).read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(e, dict):
            e["_origin"] = origin
            return e
    return None


def _derive(tool: str, args: dict) -> Optional[tuple[Any, str]]:
    """Answer from OTHER cached calls by filtering only (never scoring or reordering). (data, fetched_at) or None."""
    if tool == "get_product":
        pid = args.get("product_id")
        for e in _entries("get_product") + _entries("search_products"):
            items = [e["data"]] if e["tool"] == "get_product" else (e.get("data") or {}).get("results", [])
            for p in items:
                if isinstance(p, dict) and p.get("id") == pid:
                    return p, e["fetched_at"]
    if tool == "find_agencies" and args.get("governorate") and not args.get("latitude"):
        gov = _fold(args["governorate"])
        for e in _entries("find_agencies"):
            if _fold(e["args"].get("governorate", "")) != gov:
                continue
            rows = (e.get("data") or {}).get("results", [])
            rows = [r for r in rows if all(r.get(k) == v for k, v in args.items() if k in ("company_id", "agency_type"))]
            limit = int(args.get("limit") or len(rows) or 1)
            return {"total": len(rows), "results": rows[:limit]}, e["fetched_at"]
    if tool == "get_company":
        for e in _entries("get_company"):
            if (e.get("data") or {}).get("id") == args.get("company_id"):
                return e["data"], e["fetched_at"]
    return None


# ------------------------------------------------------------------ recommend_products: keyed on the SEGMENT (user)
#
# "agricultrice", "agriculteur", "fellaha" and "farmer" are the same visitor for the platform: its engine derives the
# segment from the activity and says so in the answer (client.segment). So a recommendation is stored under
# (segment, governorate, income_frequency, category, microinsurance), never under the activity string, and the
# activity -> segment pairs the platform returned are kept in a learned table. Offline: activity -> segment through
# that table, then the hand-written synonyms below; exact key, else the nearest entry with the same category,
# governorate and micro flag. Still only the platform's own cached answer: never re-scored, never reordered.

RECO_TOOL = "recommend_segment"
_LEARNED_FILE = "_activity_segments.json"  # leading "_": not a snapshot entry
NO_ACTIVITY = ""  # the learned segment when no activity was sent

SEGMENT_SYNONYMS: dict[str, tuple[str, ...]] = {
    "agriculteurs": ("agricultrice", "agriculteur", "agricultrices", "agriculteurs", "fellah", "fellaha", "fella7",
                     "fella7a", "fla7", "farmer", "paysan", "paysanne", "eleveur", "eleveuse", "mrabbi", "فلاح",
                     "فلاحة"),
    "professionnels": ("artisan", "artisane", "7rayfi", "7rayfiya", "hrfi", "7arfi", "commercant", "commercante",
                       "tajer", "tajra", "chauffeur", "taxi", "louage", "shopkeeper", "trader", "craftsman",
                       "independant", "independante", "حرفي", "تاجر"),
    "entreprises": ("entreprise", "societe", "pme", "sarl", "company", "sharika", "شركة"),
    "associations": ("association", "ong", "amicale", "mutuelle", "جمعية"),
    "particuliers": ("salarie", "salariee", "employe", "employee", "fonctionnaire", "etudiant", "etudiante", "student",
                     "femme au foyer", "housewife", "retraite", "retraitee", "retired", "sans emploi", "chomeur",
                     "chomeuse", "unemployed", "particulier", "موظف", "طالب"),
}


def _reco_args(segment: Optional[str], body: dict) -> dict:
    return {"segment": segment or "", "governorate": _fold(body.get("governorate") or ""),
            "income_frequency": body.get("income_frequency") or "", "category": body.get("category") or "",
            "microinsurance": bool(body.get("microinsurance"))}


def _table(d: Path) -> dict:
    try:
        t = json.loads((d / _LEARNED_FILE).read_text(encoding="utf-8"))
        return t if isinstance(t, dict) else {}
    except (OSError, ValueError):
        return {}


def _learned() -> dict:
    """The seed's activity -> segment table with the live one merged over it: a machine that never reached the API
    still resolves the demo profiles' activities."""
    return {**_table(seed_dir()), **_table(cache_dir())}


def _learn(activity: Optional[str], segment: str) -> None:
    key = _fold(activity or NO_ACTIVITY).strip()
    with _LOCK:
        table = _table(cache_dir())  # the live table only: the seed is never written by the app
        if table.get(key) == segment:
            return
        table[key] = segment
        try:
            d = cache_dir()
            d.mkdir(parents=True, exist_ok=True)
            tmp = d / (_LEARNED_FILE + ".tmp")
            tmp.write_text(json.dumps(table, ensure_ascii=False, indent=0), encoding="utf-8")
            tmp.replace(d / _LEARNED_FILE)
        except OSError as e:
            log.warning("finall learned-segment write failed: %s", e)


def segment_of(activity: Optional[str]) -> Optional[str]:
    """The platform's segment for an activity, as far as we know it offline: the learned table (what the platform
    itself answered), then the synonyms (whole words of the folded activity). None when unknown."""
    key = _fold(activity or NO_ACTIVITY).strip()
    table = _learned()
    if key in table:
        return table[key]
    words = set(re.findall(r"\w+", key))
    for seg, syns in SEGMENT_SYNONYMS.items():
        for s in syns:
            f = _fold(s)
            if (" " in f and f in key) or f in words:
                return seg
    return None


def _write_reco(body: dict, data: Any) -> None:
    client = (data or {}).get("client") or {}
    seg = client.get("segment") or ""
    if body.get("activity") or not client.get("segment_derived_from_activity"):
        _learn(body.get("activity"), seg)
    _write(RECO_TOOL, _reco_args(seg, body), data)


def _read_reco(body: dict) -> Optional[tuple[Any, str, str]]:
    """(data, fetched_at, "exact" | "nearest") from the segment-keyed snapshot, or None."""
    want = _reco_args(segment_of(body.get("activity")), body)
    hit = _read(RECO_TOOL, want) if want["segment"] else None
    match = "exact"
    if hit is None:
        same = [e for e in _entries(RECO_TOOL) if all(e["args"].get(k) == want[k]
                                                      for k in ("category", "governorate", "microinsurance"))]
        if not same:
            return None
        # Nearest: same segment first, then same income frequency, then the most recent.
        same.sort(key=lambda e: (e["args"].get("segment") == want["segment"],
                                 e["args"].get("income_frequency") == want["income_frequency"],
                                 e.get("fetched_at", "")), reverse=True)
        hit, match = same[0], "nearest"
    data = dict(hit["data"] or {})
    limit = body.get("limit")
    if limit and isinstance(data.get("recommendations"), list):
        data["recommendations"] = data["recommendations"][:int(limit)]  # a shorter list, same order
    return data, hit["fetched_at"], match


def snapshot_info() -> dict:
    """What the offline path has behind it: per tool, how many entries come from the live cache and how many from
    the seed (after the merge), with the oldest fetched_at of each; plus the learned table sizes."""
    entries = _entries()
    per_tool: dict[str, dict] = {}
    for e in entries:
        t = per_tool.setdefault(e.get("tool", "?"), {"cache": 0, "seed": 0, "cache_oldest": None,
                                                      "seed_oldest": None})
        o = e.get("_origin", "cache")
        t[o] += 1
        f = e.get("fetched_at")
        if f and (t[f"{o}_oldest"] is None or f < t[f"{o}_oldest"]):
            t[f"{o}_oldest"] = f
    learned = {"cache": len(_table(cache_dir())), "seed": len(_table(seed_dir()))}
    base = {"cache_dir": str(cache_dir()), "seed_dir": str(seed_dir()), "per_tool": per_tool,
            "learned_segments": learned,
            "cache_files": sum(1 for e in entries if e.get("_origin") == "cache"),
            "seed_files": sum(1 for e in entries if e.get("_origin") == "seed")}
    if not entries:
        return {"files": 0, "fetched_at": None, "age_s": None, **base}
    oldest = min(e.get("fetched_at", "") for e in entries)
    newest = max(e.get("fetched_at", "") for e in entries)
    try:
        age = int((datetime.now(timezone.utc) - datetime.fromisoformat(newest)).total_seconds())
    except ValueError:
        age = None
    return {"files": len(entries), "fetched_at": newest, "oldest": oldest, "age_s": age, **base}


# ------------------------------------------------------------------ HTTP

def _make_client(timeout) -> httpx2.Client:
    return httpx2.Client(timeout=timeout)  # tests replace this with a MockTransport client (no Django needed)


def _http(method: str, path: str, params: Optional[dict], body: Optional[dict]) -> dict:
    """The decoded envelope, or _Unavailable. One retry on a read timeout / 5xx / garbage; none on a dead connection."""
    if time.monotonic() < STATE.unreachable_until:
        raise _Unavailable("unreachable (marked)")
    url = settings.finall_api_base.rstrip("/") + "/" + path
    timeout = httpx2.Timeout(settings.finall_timeout_seconds, connect=min(CONNECT_TIMEOUT_S, settings.finall_timeout_seconds))
    why = ""
    for attempt in (1, 2):
        try:
            with _make_client(timeout) as c:
                r = c.request(method, url, params=params, json=body)
        except (httpx2.ConnectError, httpx2.ConnectTimeout) as e:
            STATE.unreachable_until = time.monotonic() + UNREACHABLE_S
            raise _Unavailable(f"unreachable: {type(e).__name__}") from None
        except httpx2.HTTPError as e:
            why = type(e).__name__
            continue
        if r.status_code >= 500:
            why = f"HTTP {r.status_code}"
            continue
        try:
            env = r.json()
        except ValueError:
            why = f"HTTP {r.status_code}, not JSON"
            continue
        if isinstance(env, dict) and isinstance(env.get("ok"), bool):
            return env
        why = f"HTTP {r.status_code}, no envelope"
    raise _Unavailable(why)


def call(tool: str, method: str, path: str, *, params: Optional[dict] = None, body: Optional[dict] = None,
         args: Optional[dict] = None) -> Result:
    args = args if args is not None else {**(params or {}), **(body or {})}
    args = {k: v for k, v in args.items() if v is not None}
    try:
        env = _http(method, path, {k: v for k, v in (params or {}).items() if v is not None} or None, body)
    except _Unavailable as e:
        with _LOCK:
            STATE.api_answered, STATE.last_call_at, STATE.last_error = False, _now_iso(), str(e)
        log.warning("finall %s unavailable (%s): reading the snapshot", tool, e)
        if tool == "recommend_products":
            reco = _read_reco(args)
            if reco is not None:
                return Result(ok=True, data=reco[0], source="cache", cached_at=reco[1], cache_match=reco[2])
            return Result(ok=False, error={"code": "unavailable", "message": str(e)}, source="none")
        hit = _read(tool, args)
        if hit is not None:
            return Result(ok=True, data=hit["data"], source="cache", cached_at=hit["fetched_at"])
        derived = _derive(tool, args)
        if derived is not None:
            return Result(ok=True, data=derived[0], source="cache", cached_at=derived[1])
        return Result(ok=False, error={"code": "unavailable", "message": str(e)}, source="none")
    with _LOCK:
        STATE.api_answered, STATE.last_call_at, STATE.last_error = True, _now_iso(), None
    if env["ok"]:
        if tool == "recommend_products":
            _write_reco(args, env.get("data"))  # keyed on the segment the platform derived, never the activity
        else:
            _write(tool, args, env.get("data"))
        return Result(ok=True, data=env.get("data"))
    err = env.get("error") if isinstance(env.get("error"), dict) else {"code": "invalid_input", "message": str(env.get("error"))}
    return Result(ok=False, error=err)


# ------------------------------------------------------------------ the read tools (names as in the contract)

def get_reference_values() -> Result:
    return call("get_reference_values", "GET", "reference-values/")


def search_products(query: Optional[str] = None, category: Optional[str] = None, company_id: Optional[str] = None,
                    segment: Optional[str] = None, microinsurance: Optional[bool] = None,
                    limit: Optional[int] = None) -> Result:
    params = {"query": query, "category": category, "company_id": company_id, "segment": segment,
              "microinsurance": None if microinsurance is None else ("true" if microinsurance else "false"),
              "limit": limit}
    return call("search_products", "GET", "products/", params=params)


def get_product(product_id: str) -> Result:
    return call("get_product", "GET", f"products/{quote(product_id, safe='')}/", args={"product_id": product_id})


def compare_products(product_ids: list[str]) -> Result:
    return call("compare_products", "POST", "compare/", body={"product_ids": list(product_ids)})


def recommend_products(*, governorate: Optional[str] = None, activity: Optional[str] = None,
                       income_frequency: Optional[str] = None, category: Optional[str] = None,
                       segment: Optional[str] = None, need: Optional[str] = None,
                       microinsurance: Optional[bool] = None, limit: Optional[int] = None) -> Result:
    body = {k: v for k, v in {"governorate": governorate, "activity": activity, "income_frequency": income_frequency,
                              "category": category, "segment": segment, "need": need,
                              "microinsurance": microinsurance, "limit": limit}.items()
            if v is not None}
    return call("recommend_products", "POST", "recommend/", body=body)


def find_agencies(*, governorate: Optional[str] = None, company_id: Optional[str] = None,
                  agency_type: Optional[str] = None, latitude: Optional[float] = None,
                  longitude: Optional[float] = None, limit: Optional[int] = None) -> Result:
    params = {"governorate": governorate, "company_id": company_id, "agency_type": agency_type,
              "latitude": latitude, "longitude": longitude, "limit": limit}
    return call("find_agencies", "GET", "agencies/", params=params)


def get_company(company_id: str) -> Result:
    return call("get_company", "GET", f"companies/{quote(company_id, safe='')}/", args={"company_id": company_id})


# ------------------------------------------------------------------ startup snapshot

def governorates_to_cache() -> list[str]:
    return [g.strip() for g in settings.finall_cache_governorates.split(",") if g.strip()]


def profiles_to_cache() -> list[tuple[str, Optional[str]]]:
    """FINALL_CACHE_PROFILES "agricultrice:seasonal;artisan:monthly" -> [(activity, income_frequency)]."""
    out = []
    for item in settings.finall_cache_profiles.split(";"):
        act, _, inc = item.strip().partition(":")
        if act.strip():
            out.append((act.strip(), inc.strip() or None))
    return out


CATEGORY_CODES = ("vehicle", "property", "health", "life", "accident", "agricultural", "credit-life", "other")


def prefetch() -> dict:
    """Fetch the snapshot. Never raises; returns (and keeps in STATE) what each step gave."""
    report: dict = {"started_at": _now_iso()}
    r = get_reference_values()
    report["reference_values"] = r.source if r.ok else r.code
    r = search_products(microinsurance=True, limit=20)
    report["microinsurance"] = r.source if r.ok else r.code
    if r.ok and r.source == "live":
        ids = [p.get("id") for p in (r.data or {}).get("results", []) if isinstance(p, dict)]
        report["microinsurance_products"] = len(ids)
        report["microinsurance_details"] = sum(1 for pid in ids if pid and get_product(pid).source == "live")
    for gov in governorates_to_cache():
        r = find_agencies(governorate=gov, limit=AGENCY_SNAPSHOT_LIMIT)
        if not r.ok and r.code == "invalid_input":  # the limit cap is not in the contract: retry with the documented max
            r = find_agencies(governorate=gov, limit=20)
        report[f"agencies:{gov}"] = (r.source, len((r.data or {}).get("results", []))) if r.ok else r.code
    # The demo's recommendations: every profile x governorate x category, with and without the micro filter, with
    # the same limit the bot asks for, so an outage still answers what the demo asks (keyed on the segment).
    from assistant.finall.products import ASKED
    ok = failed = 0
    for act, inc in profiles_to_cache():
        for gov in governorates_to_cache():
            for cat in CATEGORY_CODES:
                for micro in (True, None):
                    if time.monotonic() < STATE.unreachable_until:
                        failed += 1
                        continue  # the API is down: do not wait 1.5 s 32 times
                    r = recommend_products(governorate=gov, activity=act, income_frequency=inc, category=cat,
                                           microinsurance=micro, limit=ASKED)
                    ok, failed = (ok + 1, failed) if r.ok and r.source == "live" else (ok, failed + 1)
    report["recommendations"] = {"live": ok, "not_fetched": failed}
    report["finished_at"] = _now_iso()
    STATE.prefetch = report
    log.info("finall snapshot: %s", report)
    return report


def prefetch_in_background() -> threading.Thread:
    t = threading.Thread(target=prefetch, name="finall-prefetch", daemon=True)
    t.start()
    return t


def health() -> dict:
    return {
        "api_base": settings.finall_api_base,
        "api_answered": STATE.api_answered,
        "last_call_at": STATE.last_call_at,
        "last_error": STATE.last_error,
        "unreachable_for_s": max(0, round(STATE.unreachable_until - time.monotonic(), 1)) or None,
        "snapshot": snapshot_info(),
        "prefetch": STATE.prefetch or None,
    }
