"""The micro-insurance pass against the REAL platform answers (finall_captured_micro.json, captured 5 December
2026), not the test-built ones: same shape as the constructed fixture, and the flow gives the right answer."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from assistant.api import app
from assistant.tests.finall_stub import CONSTRUCTED, envelope, micro_or

CAPTURED = json.loads((Path(__file__).parent / "fixtures" / "finall_captured_micro.json").read_text(encoding="utf-8"))
ENDA = "pr-new-enda-micro-assurance-hosp"


def real(name):
    return json.loads(json.dumps(CAPTURED[name]["response"]))


@pytest.fixture
def client():
    return TestClient(app)


def say(client, message):
    r = client.post("/assistant/chat", json={"message": message})
    assert r.status_code == 200, r.text
    return r.json()


def _keys(env):
    d = env["data"]
    recs = d["recommendations"]
    return set(d), set(d["client"]), set().union(*(set(r) for r in recs)) if recs else None


def test_the_capture_is_labelled_as_one():
    assert CAPTURED["_source"].startswith("CAPTURED") and "finall_captured_micro.json" in CONSTRUCTED["_source"]


@pytest.mark.parametrize("name", ["recommend_micro_farmer", "recommend_micro_health", "recommend_micro_vehicle"])
def test_the_constructed_fixture_has_the_real_shape(name):
    top, client_keys, rec_keys = _keys(real(name))
    c_top, c_client, c_rec = _keys(CONSTRUCTED["recommend_micro_farmer"])
    assert top == c_top and client_keys == c_client
    if rec_keys is not None:
        assert c_rec <= rec_keys  # the platform only added kashy_compatible since
        assert rec_keys - c_rec <= {"kashy_compatible"}


def test_every_captured_item_is_a_micro_insurance_and_the_counts_add_up():
    for name in ("recommend_micro_farmer", "recommend_micro_health", "recommend_micro_vehicle"):
        d = real(name)["data"]
        assert all(r["is_microinsurance"] for r in d["recommendations"])
        assert sum(x["count"] for x in d["excluded_reasons"]) == d["excluded_count"]
        assert d["eligible_count"] + d["excluded_count"] == 338


def test_real_health_request_gets_the_real_enda_hospitalisation(client, finall):
    finall.routes[("POST", "recommend/")] = micro_or(real("recommend_micro_health"), envelope("recommend_products"))
    body = say(client, "Je cherche une assurance santé à Kairouan, je suis agricultrice, mes revenus sont saisonniers")
    assert body["offer_ids"][0] == ENDA
    assert "Il n'y a pas de micro-assurance" not in body["reply_text"]


def test_real_farmer_answer_drops_credit_life_without_a_loan(client, finall):
    finall.routes[("POST", "recommend/")] = micro_or(real("recommend_micro_farmer"), envelope("recommend_products"))
    body = say(client, "Je cherche une assurance santé à Kairouan, je suis agricultrice, mes revenus sont saisonniers")
    credit_life = {r["product_id"] for r in real("recommend_micro_farmer")["data"]["recommendations"]
                   if r["category"] == "credit-life"}
    assert credit_life and not credit_life & set(body["offer_ids"])


def test_real_vehicle_answer_falls_back_to_regular_insurers_and_says_so(client, finall):
    finall.routes[("POST", "recommend/")] = micro_or(real("recommend_micro_vehicle"), envelope("recommend_products"))
    body = say(client, "Je cherche une assurance pour ma voiture à Kairouan, je suis agricultrice, "
                       "mes revenus sont saisonniers")
    assert "Il n'y a pas de micro-assurance sur la plateforme pour ce besoin" in body["reply_text"]
