"""data/seed/: the demo's tracked offline seed, read after the live cache (data/cache/), never written by the app.
The fresh-clone case: no cache at all, the platform unreachable, the seed answers, dated with its own fetched_at."""

import json
import shutil

import httpx2
import pytest
from fastapi.testclient import TestClient

from assistant.api import app
from assistant.finall import client, promote_seed
from assistant.tests.finall_stub import envelope

FARMER = {"governorate": "Kairouan", "activity": "agricultrice", "income_frequency": "seasonal", "category": "health",
          "limit": 3}
OLD = "2026-11-30T09:00:00+00:00"


@pytest.fixture
def api(finall):
    return finall


def _down(api):
    for k in list(api.routes):
        api.routes[k] = httpx2.ConnectError("refused", request=httpx2.Request("GET", "http://x/"))
    client.STATE.unreachable_until = 0.0


def _capture_promote_and_wipe_cache(capsys=None):
    """While "online": the startup preload; then promote; then a fresh clone (no live cache)."""
    client.prefetch()
    report = promote_seed.promote(out=lambda *_: None)
    shutil.rmtree(client.cache_dir())
    return report


def _age_seed(fetched_at=OLD):
    for f in client.seed_dir().glob("*.json"):
        if f.name.startswith("_"):
            continue
        e = json.loads(f.read_text(encoding="utf-8"))
        e["fetched_at"] = fetched_at
        f.write_text(json.dumps(e, ensure_ascii=False), encoding="utf-8")


def say(c, message, sid=None):
    r = c.post("/assistant/chat", json={"message": message, "session_id": sid})
    assert r.status_code == 200
    return r.json()


# ------------------------------------------------------------------ the fresh clone

def test_fresh_clone_with_the_platform_down_answers_from_the_seed(api):
    report = _capture_promote_and_wipe_cache()
    assert report["entries"] > 0 and report["learned"] >= 1
    _age_seed()
    _down(api)
    c = TestClient(app)
    sid = say(c, "Hello, I am a farmer in Kairouan and I am paid by season. What insurance is there for me?")["session_id"]
    body = say(c, "Health", sid)  # "farmer" -> resolved through the seed's learned table + synonyms
    assert body["offer_ids"] == ["pr-mae-sahtek"] and body["data_source"] == "cache"
    assert body["data_snapshot_at"] == OLD
    assert body["reply_text"].rstrip().endswith("(Product data: local copy of the platform from 2026-11-30 09:00.)")
    assert not client.cache_dir().exists() or not list(client.cache_dir().glob("*.json"))


def test_the_seed_learned_table_resolves_offline_without_any_cache(api):
    _capture_promote_and_wipe_cache()
    assert client._learned() == {"agricultrice": "agriculteurs"}
    assert client.segment_of("agricultrice") == "agriculteurs"


# ------------------------------------------------------------------ cache over seed

def test_the_live_cache_wins_over_the_seed_for_the_same_key(api):
    client.get_reference_values()
    promote_seed.promote(out=lambda *_: None)
    _age_seed()
    client.get_reference_values()  # fresher, in the live cache
    entries = client._entries("get_reference_values")
    assert len(entries) == 1 and entries[0]["_origin"] == "cache" and entries[0]["fetched_at"] != OLD
    assert client._read("get_reference_values", {})["_origin"] == "cache"
    shutil.rmtree(client.cache_dir())
    assert client._read("get_reference_values", {})["_origin"] == "seed"


def test_the_live_learned_table_is_merged_over_the_seed_one(api):
    client.seed_dir().mkdir(parents=True)
    (client.seed_dir() / client._LEARNED_FILE).write_text(json.dumps({"fellaha": "agriculteurs", "x": "entreprises"}),
                                                          encoding="utf-8")
    client.cache_dir().mkdir(parents=True)
    (client.cache_dir() / client._LEARNED_FILE).write_text(json.dumps({"x": "particuliers"}), encoding="utf-8")
    assert client._learned() == {"fellaha": "agriculteurs", "x": "particuliers"}


# ------------------------------------------------------------------ the app never writes the seed

def test_nothing_in_the_running_app_writes_the_seed(api):
    client.prefetch()
    c = TestClient(app)
    sid = say(c, "Quelle assurance santé existe pour moi ? Agricultrice à Kairouan, revenus saisonniers")["session_id"]
    say(c, "La santé", sid)
    _down(api)
    say(c, "Je cherche une assurance santé à Kairouan, je suis agricultrice, mes revenus sont saisonniers")
    assert not client.seed_dir().exists()


# ------------------------------------------------------------------ promote

def test_promote_copies_atomically_keeps_seed_only_entries_and_prints(api):
    client.seed_dir().mkdir(parents=True)
    keep = client.seed_dir() / "get_company-keepme.json"
    keep.write_text(json.dumps({"tool": "get_company", "args": {"company_id": "x"}, "fetched_at": OLD, "data": {}}),
                    encoding="utf-8")
    client.recommend_products(**FARMER)
    client.get_reference_values()
    lines = []
    report = promote_seed.promote(out=lines.append)
    assert report["entries"] == 2 and keep.exists()
    assert not list(client.seed_dir().glob("*.tmp"))
    printed = "\n".join(lines)
    assert "added" in printed and "recommend_segment(" in printed and "get_reference_values(" in printed
    assert "Commit data/seed/" in printed
    same = {f.name for f in client.cache_dir().glob("*.json")} <= {f.name for f in client.seed_dir().glob("*.json")}
    assert same
    lines.clear()
    promote_seed.promote(out=lines.append)
    assert "replaced" in "\n".join(lines)


def test_promote_with_no_cache_says_so(api):
    lines = []
    assert promote_seed.promote(out=lines.append) == {"entries": 0, "learned": 0}
    assert "Nothing to promote" in lines[0]


# ------------------------------------------------------------------ /health: is the offline story real?

def test_health_counts_cache_and_seed_per_tool_with_their_oldest_date(api):
    client.recommend_products(**FARMER)
    promote_seed.promote(out=lambda *_: None)
    _age_seed()
    client.get_reference_values()  # only in the cache
    snap = TestClient(app).get("/health").json()["finall_api"]["snapshot"]
    reco = snap["per_tool"]["recommend_segment"]
    assert reco["cache"] == 1 and reco["seed"] == 0  # same key in both: the cache entry counts, fresher
    shutil.rmtree(client.cache_dir())
    snap = TestClient(app).get("/health").json()["finall_api"]["snapshot"]
    assert snap["per_tool"]["recommend_segment"] == {"cache": 0, "seed": 1, "cache_oldest": None, "seed_oldest": OLD}
    assert snap["seed_files"] == 1 and snap["cache_files"] == 0 and snap["learned_segments"] == {"cache": 0, "seed": 1}
    assert snap["seed_dir"].endswith("finall_seed")


def test_the_committed_seed_is_never_read_by_tests(api):
    from assistant.settings import PROJECT_ROOT
    assert client.seed_dir() != PROJECT_ROOT / "data" / "seed"
