"""capture_seed.py (repo root, stdlib only) must write exactly what the assistant reads.

It duplicates the client's key derivation on purpose (it cannot import the assistant), so these tests pin the two
copies together: same keys, same args, same literals, same files as the client's own preload, read back as seed.
"""

import ast
import json
import subprocess
import sys

import httpx2
import pytest
from fastapi.testclient import TestClient

import capture_seed as cs
from assistant.api import app
from assistant.finall import client, products, vocab
from assistant.settings import PROJECT_ROOT, Settings, settings
from assistant.tests.finall_stub import FinallStub, envelope

GOVS_ACCENTED = ["Kairouan", "Sousse", "Béja", "Gabès", "Médenine", "Kébili", "La Manouba"]


def stub_fetch(stub: FinallStub):
    """capture_seed's fetch, routed through the contract stub instead of urllib (no Django)."""
    def fetch(method, url, body):
        req = httpx2.Request(method, url, json=body) if body is not None else httpx2.Request(method, url)
        return cs.decode(stub.handler(req).content)  # the same decoding and envelope check as http_fetch
    return fetch


def run_capture(out, stub=None, say=lambda *_: None):
    stub = stub or FinallStub()
    return cs.Capture(cs.api_root("http://finall.test"), out, fetch=stub_fetch(stub), say=say).run(), stub


# ------------------------------------------------------------------ the two key functions agree

ARGS_TABLE = [
    ("get_reference_values", {}),
    ("search_products", {"microinsurance": "true", "limit": 20}),
    ("get_product", {"product_id": "pr-new-enda-micro-assurance-hosp"}),
    ("get_company", {"company_id": "imf-enda-tamweel"}),
    *[("find_agencies", {"governorate": g, "limit": n}) for g in GOVS_ACCENTED for n in (100, 20)],
]


@pytest.mark.parametrize("tool, args", ARGS_TABLE)
def test_key_agrees_for_every_tool(tool, args):
    assert cs.key(tool, args) == client._key(tool, args)


@pytest.mark.parametrize("gov", GOVS_ACCENTED)
@pytest.mark.parametrize("category", vocab.CATEGORY_CODES)
@pytest.mark.parametrize("micro", [True, None])
def test_recommendation_args_and_key_agree(gov, category, micro):
    body = {"governorate": gov, "activity": "agricultrice", "income_frequency": "seasonal", "category": category,
            "limit": 3}
    if micro:
        body["microinsurance"] = True
    for seg in ("agriculteurs", "particuliers", ""):
        a, b = cs.reco_args(seg, body), client._reco_args(seg, body)
        assert a == b
        assert cs.key(cs.RECO_TOOL, a) == client._key(client.RECO_TOOL, b)


def test_fold_and_names_agree():
    for s in ("Béja", "Gabès", "Médenine", "AGRICULTRICE", "fellaha ", "عامل"):
        assert cs.fold(s) == client._fold(s)
    assert cs.RECO_TOOL == client.RECO_TOOL and cs.LEARNED_FILE == client._LEARNED_FILE


def test_the_literals_match_the_assistant_defaults():
    defaults = Settings.model_fields
    assert cs.GOVERNORATES == [g.strip() for g in defaults["finall_cache_governorates"].default.split(",")]
    profiles = [tuple(p.split(":")) for p in defaults["finall_cache_profiles"].default.split(";")]
    assert cs.PROFILES == profiles
    assert cs.CATEGORIES == list(vocab.CATEGORY_CODES) == list(client.CATEGORY_CODES)
    assert cs.RECO_LIMIT == products.ASKED and cs.AGENCY_LIMIT == client.AGENCY_SNAPSHOT_LIMIT


# ------------------------------------------------------------------ same files as the client's own preload

def test_capture_writes_the_same_files_as_the_client_preload(monkeypatch):
    monkeypatch.setattr(settings, "finall_cache_governorates", ",".join(cs.GOVERNORATES))
    monkeypatch.setattr(settings, "finall_cache_profiles", ";".join(f"{a}:{i}" for a, i in cs.PROFILES))
    client.prefetch()  # writes data/cache (tmp) through the client
    code, _ = run_capture(client.seed_dir())
    assert code == 0
    cache = {f.name for f in client.cache_dir().glob("*.json")}
    seed = {f.name for f in client.seed_dir().glob("*.json")}
    assert cache == seed and len(seed) > 30  # incl. the learned table
    for name in seed:  # same tool, args and data; only fetched_at differs
        a = json.loads((client.cache_dir() / name).read_text(encoding="utf-8"))
        b = json.loads((client.seed_dir() / name).read_text(encoding="utf-8"))
        if name.startswith("_"):
            assert a == b
        else:
            assert {k: a[k] for k in ("tool", "args", "data")} == {k: b[k] for k in ("tool", "args", "data")}
            assert set(b) == {"tool", "args", "fetched_at", "data"}


# ------------------------------------------------------------------ the seed it writes is read back as seed

def test_a_captured_seed_is_read_back_as_seed_entries(finall):
    code, _ = run_capture(client.seed_dir())
    assert code == 0 and not client.cache_dir().exists()
    entries = client._entries()
    assert entries and {e["_origin"] for e in entries} == {"seed"}
    assert client._read("get_reference_values", {})["_origin"] == "seed"
    assert client._learned() == {"agricultrice": "agriculteurs"}
    snap = client.snapshot_info()
    assert snap["per_tool"]["recommend_segment"]["seed"] == 32 and snap["cache_files"] == 0
    # A fresh clone with the platform down: the demo answers from what the capture wrote.
    for k in list(finall.routes):
        finall.routes[k] = httpx2.ConnectError("refused", request=httpx2.Request("GET", "http://x/"))
    c = TestClient(app)
    sid = c.post("/assistant/chat", json={"message": "aslema, ana fella7a fel 9ayrawen w dakhli bel mousem. "
                                                     "chnowa famma ta2min lia?"}).json()["session_id"]
    body = c.post("/assistant/chat", json={"message": "sa77a", "session_id": sid}).json()
    assert body["offer_ids"] == ["pr-mae-sahtek"] and body["data_source"] == "cache"
    assert c.get("/health").json()["finall_api"]["snapshot"]["seed_files"] > 30


# ------------------------------------------------------------------ failures are loud

def test_zero_recommendations_exits_non_zero_and_says_so(tmp_path):
    stub = FinallStub()
    stub.routes[("POST", "recommend/")] = envelope("error_invalid_category")
    lines = []
    code, _ = run_capture(tmp_path / "seed", stub, say=lines.append)
    text = "\n".join(lines)
    assert code == 1 and "FAILED recommend_products" in text and "no recommend_products answer" in text


def test_unreachable_platform_exits_2(tmp_path, capsys, monkeypatch):
    def down(method, url, body):
        raise cs.Unreachable("connection refused")
    monkeypatch.setattr(cs, "http_fetch", down)
    assert cs.main(["--base", "http://127.0.0.1:9", "--out", str(tmp_path / "seed")]) == 2
    assert "cannot reach the platform at http://127.0.0.1:9/api/tools/" in capsys.readouterr().out


def test_a_server_that_is_not_the_platform_stops_at_once(tmp_path):
    stub = FinallStub()
    stub.routes[("GET", "reference-values/")] = httpx2.Response(404, json={"detail": "Not Found"})  # another app
    lines = []
    code, _ = run_capture(tmp_path / "seed", stub, say=lines.append)
    assert code == 2 and any("it is not the FinAll platform's tools API" in x for x in lines)
    assert len(stub.requests) == 1 and not (tmp_path / "seed").exists()


def test_the_base_url_becomes_the_tools_root():
    assert cs.api_root("http://localhost:8000") == "http://localhost:8000/api/tools/"
    assert cs.api_root("http://localhost:8000/api/tools/") == "http://localhost:8000/api/tools/"


# ------------------------------------------------------------------ stdlib only, runs on a bare Python

def test_imports_are_standard_library_only():
    tree = ast.parse((PROJECT_ROOT / "capture_seed.py").read_text(encoding="utf-8"))
    names = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    names |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert names <= set(sys.stdlib_module_names) | {"__future__"}, names


def test_runs_with_no_site_packages():
    # -I: isolated (no user site, no PYTHONPATH), -S: no site-packages at all: a bare Python.
    r = subprocess.run([sys.executable, "-I", "-S", str(PROJECT_ROOT / "capture_seed.py"), "--help"],
                       capture_output=True, text=True, cwd=PROJECT_ROOT)
    assert r.returncode == 0 and "--base" in r.stdout and "--out" in r.stdout
