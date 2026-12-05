"""Stage 1: the FinAll API client and its on-disk snapshot. Offline: the contract's real responses, no Django."""

import json
import os

import httpx2
import pytest
from fastapi.testclient import TestClient

from assistant.api import app
from assistant.finall import client
from assistant.settings import settings
from assistant.tests.finall_stub import CONTRACT, envelope, plug


@pytest.fixture
def api(monkeypatch):
    return plug(monkeypatch)


def _req(e):
    return httpx2.Request("GET", "http://finall.test/")


# ------------------------------------------------------------------ the seven read tools, live

def test_default_base_url_keeps_the_django_trailing_slash():
    from assistant.settings import Settings
    assert Settings.model_fields["finall_api_base"].default == "http://localhost:8000/api/tools/"


@pytest.mark.parametrize("call, name, method, path", [
    (lambda: client.get_reference_values(), "get_reference_values", "GET", "reference-values/"),
    (lambda: client.search_products(query="hospitalisation", microinsurance=True, limit=2), "search_products", "GET",
     "products/"),
    (lambda: client.get_product("pr-new-enda-micro-assurance-hosp"), "get_product", "GET",
     "products/pr-new-enda-micro-assurance-hosp/"),
    (lambda: client.compare_products(["pr-new-enda-micro-assurance-hosp", "pr-new-mnet-maladie-complementaire"]),
     "compare_products", "POST", "compare/"),
    (lambda: client.recommend_products(governorate="Kairouan", activity="agricultrice", income_frequency="seasonal",
                                       category="health", limit=2), "recommend_products", "POST", "recommend/"),
    (lambda: client.find_agencies(governorate="Kasserine", limit=2), "find_agencies_governorate", "GET", "agencies/"),
    (lambda: client.get_company("imf-enda-tamweel"), "get_company", "GET", "companies/imf-enda-tamweel/"),
])
def test_each_tool_sends_the_contract_request_and_returns_its_data(api, call, name, method, path):
    r = call()
    assert r.ok and r.source == "live" and r.cached_at is None
    assert r.data == envelope(name)["data"]
    sent = api.requests[-1]
    want = CONTRACT[name]["request"]
    assert (sent["method"], sent["path"]) == (method, path) == (want["method"], want["path"])
    assert sent["params"] == want.get("params", {})
    assert sent["body"] == want.get("body")


def test_no_write_tool_is_implemented():
    assert not hasattr(client, "get_or_create_client") and not hasattr(client, "create_contact_request")


# ------------------------------------------------------------------ ok:false is data, not an exception

@pytest.mark.parametrize("name, code", [("error_invalid_category", "invalid_input"), ("error_not_found", "not_found"),
                                        ("error_no_profile", "invalid_input")])
def test_ok_false_comes_back_as_data(api, name, code):
    api.routes[("POST", "recommend/")] = envelope(name)
    r = client.recommend_products(category="voiture")
    assert not r.ok and r.code == code and r.error["message"] == envelope(name)["error"]["message"]
    assert r.source == "live" and len(api.requests) == 1  # an answer: never retried
    assert client.STATE.api_answered is True
    assert client.snapshot_info()["files"] == 0  # an error is never cached


# ------------------------------------------------------------------ timeout, retry, unavailable

def test_one_retry_after_a_5xx_then_the_answer(api):
    api.routes[("GET", "reference-values/")] = [httpx2.Response(502, text="bad gateway"), envelope("get_reference_values")]
    r = client.get_reference_values()
    assert r.ok and r.source == "live" and len(api.requests) == 2


def test_two_read_timeouts_mean_unavailable_and_nothing_cached(api):
    api.routes[("GET", "reference-values/")] = httpx2.ReadTimeout("slow", request=_req(None))
    r = client.get_reference_values()
    assert not r.ok and r.code == "unavailable" and r.source == "none" and len(api.requests) == 2
    assert client.STATE.api_answered is False


def test_the_timeout_is_ten_seconds_per_attempt(api, monkeypatch):
    seen = []
    real = api.factory
    monkeypatch.setattr(client, "_make_client", lambda timeout: (seen.append(timeout), real(timeout))[1])
    client.get_reference_values()
    assert seen[0].read == settings.finall_timeout_seconds == 10.0 and seen[0].connect == client.CONNECT_TIMEOUT_S


def test_a_dead_connection_is_not_retried_and_is_skipped_for_a_while(api):
    client.get_reference_values()  # live: snapshot written
    api.routes[("GET", "reference-values/")] = httpx2.ConnectError("refused", request=_req(None))
    n = len(api.requests)
    r = client.get_reference_values()
    assert r.ok and r.source == "cache" and len(api.requests) == n + 1  # one attempt only
    r = client.get_reference_values()
    assert r.ok and r.source == "cache" and len(api.requests) == n + 1  # marked unreachable: no request at all
    assert client.health()["unreachable_for_s"] > 0


def test_html_from_the_wrong_server_is_unavailable_not_a_crash(api):
    # Our own backend on :8000 answering 404 HTML: not the platform.
    api.routes[("GET", "reference-values/")] = httpx2.Response(404, text="<html>Not Found</html>")
    r = client.get_reference_values()
    assert not r.ok and r.code == "unavailable"


# ------------------------------------------------------------------ the snapshot

def test_a_failed_call_reads_the_snapshot_with_its_timestamp(api):
    live = client.recommend_products(governorate="Kairouan", activity="agricultrice", income_frequency="seasonal",
                                     category="health", limit=2)
    api.routes[("POST", "recommend/")] = httpx2.ReadTimeout("slow", request=_req(None))
    r = client.recommend_products(governorate="Kairouan", activity="agricultrice", income_frequency="seasonal",
                                  category="health", limit=2)
    assert r.ok and r.source == "cache" and r.cached_at and r.data == live.data  # same order, same scores


def test_prefetch_stores_reference_values_microinsurance_and_agencies(api, monkeypatch):
    monkeypatch.setattr(settings, "finall_cache_governorates", "Sousse, Kairouan")
    report = client.prefetch()
    sent = [(q["method"], q["path"], q["params"]) for q in api.requests]
    assert ("GET", "reference-values/", {}) in sent
    assert ("GET", "products/", {"microinsurance": "true", "limit": "20"}) in sent
    assert ("GET", "products/pr-new-enda-micro-assurance-hosp/", {}) in sent  # full detail of each micro product
    assert ("GET", "agencies/", {"governorate": "Sousse", "limit": "100"}) in sent
    assert ("GET", "agencies/", {"governorate": "Kairouan", "limit": "100"}) in sent
    assert report["reference_values"] == "live" and report["microinsurance_details"] == 1
    assert client.snapshot_info()["files"] == 5


def test_prefetch_retries_agencies_with_the_documented_limit_if_100_is_refused(api):
    api.routes[("GET", "agencies/")] = [envelope("error_invalid_category"), envelope("find_agencies_governorate")]
    client.prefetch()
    limits = [q["params"].get("limit") for q in api.requests if q["path"] == "agencies/"]
    assert limits == ["100", "20"]


def test_prefetch_never_raises_when_the_api_is_down(api):
    for k in list(api.routes):
        api.routes[k] = httpx2.ConnectError("refused", request=_req(None))
    report = client.prefetch()
    assert report["reference_values"] == "unavailable"


def test_cached_agencies_answer_a_governorate_query_by_filtering_only(api):
    client.prefetch()
    api.routes[("GET", "agencies/")] = httpx2.ConnectError("refused", request=_req(None))
    r = client.find_agencies(governorate="sousse", limit=1)  # other args, other case: derived, not exact
    assert r.ok and r.source == "cache" and r.data["results"] == envelope("find_agencies_governorate")["data"]["results"][:1]
    assert client.find_agencies(governorate="Tozeur").code == "unavailable"  # never invented


def test_cached_product_detail_answers_get_product(api):
    client.search_products(query="hospitalisation", microinsurance=True, limit=2)
    api.routes[("GET", "products/pr-new-enda-micro-assurance-hosp/")] = httpx2.ConnectError("x", request=_req(None))
    r = client.get_product("pr-new-enda-micro-assurance-hosp")
    assert r.ok and r.source == "cache" and r.data["id"] == "pr-new-enda-micro-assurance-hosp"


def test_the_snapshot_lives_under_the_cache_dir_only(api, tmp_path):
    client.get_reference_values()
    files = list((tmp_path / "finall_cache").glob("*.json"))
    assert len(files) == 1 and json.loads(files[0].read_text(encoding="utf-8"))["tool"] == "get_reference_values"


# ------------------------------------------------------------------ /health

def test_health_reports_whether_the_api_answered_and_the_snapshot_age(api):
    c = TestClient(app)
    h = c.get("/health").json()["finall_api"]
    assert h["api_answered"] is None and h["snapshot"]["files"] == 0
    client.get_reference_values()
    h = c.get("/health").json()["finall_api"]
    assert h["api_answered"] is True and h["snapshot"]["files"] == 1 and h["snapshot"]["age_s"] is not None
    assert h["api_base"] == settings.finall_api_base


def test_startup_prefetch_runs_only_when_enabled(monkeypatch):
    calls = []
    monkeypatch.setattr(client, "prefetch_in_background", lambda: calls.append(1))
    with TestClient(app):
        pass
    assert calls == []  # conftest switches it off
    monkeypatch.setattr(settings, "finall_prefetch", True)
    with TestClient(app):
        pass
    assert calls == [1]


# ------------------------------------------------------------------ the one live smoke test (by hand)

@pytest.mark.skipif(os.environ.get("FINALL_LIVE_TESTS") != "1", reason="FINALL_LIVE_TESTS=1 to run against Django")
def test_live_smoke_reference_values_and_the_micro_insurance_shape(monkeypatch):
    """Run by hand against the real Django. Fails LOUDLY when the live shape differs from what the templates read:
    the micro-insurance fixtures (finall_constructed.json) are test-built, and 600 green tests prove nothing about
    live data if a field is missing, renamed or empty."""
    from assistant.settings import Settings
    from assistant.tests.finall_stub import CONSTRUCTED
    monkeypatch.setattr(settings, "finall_api_base", Settings().finall_api_base)
    monkeypatch.setattr(client, "_make_client", lambda timeout: httpx2.Client(timeout=timeout))
    r = client.get_reference_values()
    assert r.ok and r.source == "live", r.error
    assert [c["code"] for c in r.data["categories"]] == [c["code"] for c in envelope("get_reference_values")["data"]["categories"]]
    assert len(r.data["governorates"]) == 24

    # The farmer profile with the micro-insurance filter, without and with the category (the bot always sends one).
    want_rec = set(CONSTRUCTED["recommend_micro_farmer"]["data"]["recommendations"][0])
    assert want_rec == set(envelope("recommend_products")["data"]["recommendations"][0])  # fixture = captured shape
    want_data = set(envelope("recommend_products")["data"])
    profile = {"governorate": "Kairouan", "activity": "agricultrice", "income_frequency": "seasonal"}
    for extra in ({}, {"category": "health"}):
        r = client.recommend_products(**profile, **extra, microinsurance=True, limit=3)
        assert r.ok and r.source == "live", (extra, r.error)
        d = r.data
        assert want_data <= set(d), (extra, "missing data fields", want_data - set(d))
        print(f"\nLIVE micro {extra or 'no category'}: eligible {d['eligible_count']}, excluded {d['excluded_count']}, "
              f"results {[(x.get('product_id'), x.get('category')) for x in d['recommendations']]}")
        print("  excluded_reasons:", d["excluded_reasons"])
        micro = [x for x in d["excluded_reasons"] if str(x.get("reason", "")).startswith("Pas une micro-assurance")]
        assert micro and isinstance(micro[0]["count"], int), ("no 'Pas une micro-assurance' reason", d["excluded_reasons"])
        if not extra:
            assert d["recommendations"], "the farmer profile under the micro filter returned nothing"
        for rec in d["recommendations"]:
            pid = rec.get("product_id")
            assert want_rec <= set(rec), (pid, "missing fields", want_rec - set(rec), "extra", set(rec) - want_rec)
            assert rec["is_microinsurance"] is True, pid
            assert rec["status"] in ("verified", "to verify", "incomplete"), (pid, rec["status"])
            assert rec["reasons"] and rec["to_verify"], (pid, "empty reasons or to_verify")
            assert rec["score_breakdown"] and all({"criterion", "points"} <= set(b) for b in rec["score_breakdown"]), pid
            # The template translates reasons through the criterion codes, one per reason.
            assert len(rec["score_breakdown"]) == len(rec["reasons"]), (pid, rec["score_breakdown"], rec["reasons"])
            assert rec["local_agencies"] is None or isinstance(rec["local_agencies"], int), pid
            assert rec["source_url"], pid
