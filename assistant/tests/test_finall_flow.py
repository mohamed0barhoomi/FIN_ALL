"""Stage 2: products come from the FinAll platform (recommend_products), never from a list of ours.

Offline: the stub answers with the contract's real captured responses (finall_contract.json) and, for the
micro-insurance pass, with test-built answers (finall_constructed.json, labelled as such).
"""

import copy

import httpx2
import pytest
from fastapi.testclient import TestClient

from assistant.api import app
from assistant.finall import products, vocab
from assistant.providers import template
from assistant.tests.finall_stub import CONTRACT, envelope, micro_or

REQ_FR = "Je cherche une assurance santé à Kairouan, je suis agricultrice, mes revenus sont saisonniers"
EXISTS_FR = "Quelle assurance santé existe pour moi ? Je suis agricultrice à Kairouan, mes revenus sont saisonniers"
SCARCITY_FR = ("Sur 338 produits de la plateforme, 332 sont écartés : « Pas une micro-assurance (filtre "
               "micro-assurance uniquement) ».")
SAHTEK = "pr-mae-sahtek"
ENDA = "pr-new-enda-micro-assurance-hosp"


@pytest.fixture
def client():
    return TestClient(app)


def say(client, message, sid=None, **extra):
    r = client.post("/assistant/chat", json={"message": message, "session_id": sid, **extra})
    assert r.status_code == 200, r.text
    return r.json()


def recommend_route(finall, micro, regular):
    finall.routes[("POST", "recommend/")] = micro_or(micro, regular)


# ------------------------------------------------------------------ the platform's answer, untouched

def test_the_platform_order_is_kept_never_re_ranked(client, finall):
    regular = envelope("recommend_products")
    second = copy.deepcopy(regular["data"]["recommendations"][0])
    second.update(product_id="pr-second", name="Second", score=99)  # a higher score, listed second by the platform
    regular["data"]["recommendations"].append(second)
    recommend_route(finall, envelope("recommend_micro_none"), regular)
    body = say(client, REQ_FR)
    assert body["offer_ids"] == [SAHTEK, "pr-second"]  # their order, not ours
    assert [p["id"] for p in body["products"]] == [SAHTEK, "pr-second"]
    assert "99" not in body["reply_text"]  # the score is theirs: never shown, never used


def test_status_and_source_are_always_shown(client):
    body = say(client, REQ_FR)
    assert "Informations à confirmer à l'agence (statut sur la plateforme : incomplet)" in body["reply_text"]
    assert "Source : https://www.mae.tn/fr/particuliers/sante-individuelle" in body["reply_text"]
    assert body["products"][0]["status"] == "incomplete" and body["products"][0]["source_url"]


def test_the_quote_message_is_theirs_and_no_price_appears(client):
    text = say(client, REQ_FR)["reply_text"]
    assert "Tarif non publié : demandez un devis à l'agence." in text
    assert "DT" not in text and "dinar" not in text.lower()


def test_no_match_uses_the_platform_excluded_reasons_and_counts(client, finall):
    empty = envelope("recommend_products")
    empty["data"]["recommendations"] = []
    recommend_route(finall, envelope("recommend_micro_none"), empty)
    body = say(client, REQ_FR)
    text = body["reply_text"]
    assert body["offer_ids"] == [] and "(312 écartées)" in text
    assert "• Catégorie Autres assurances, vous cherchez : Santé : 116" in text
    assert "Santé" not in body["choices"] and len(body["choices"]) == 7  # the other categories


# ------------------------------------------------------------------ two passes: micro-insurance first

def test_the_first_pass_asks_for_micro_insurance(client, finall):
    say(client, REQ_FR)
    sent = [q["body"] for q in finall.requests if q["path"] == "recommend/"]
    assert sent[0]["microinsurance"] is True and "microinsurance" not in sent[1]


def test_micro_insurance_for_the_need_is_shown_with_the_scarcity_numbers(client, finall):
    recommend_route(finall, envelope("recommend_micro_farmer"), envelope("recommend_products"))
    body = say(client, EXISTS_FR)  # "what exists for me?": the scarcity line is the answer
    text = body["reply_text"]
    assert body["offer_ids"] == [ENDA]  # health only; the credit-life ones set aside (no loan mentioned)
    assert len([q for q in finall.requests if q["path"] == "recommend/"]) == 1  # no second pass needed
    assert "6 micro-assurances correspondent" in text
    assert SCARCITY_FR in text  # their reason string, verbatim, no editorial
    assert "Contrat emprunteur" not in text


def test_no_micro_insurance_for_the_need_falls_back_to_regular_and_says_so(client):
    body = say(client, REQ_FR)  # default stub: the micro pass has none for health
    text = body["reply_text"]
    assert body["offer_ids"] == [SAHTEK]  # never "nothing exists" when regular insurers have products
    assert text.startswith("Il n'y a pas de micro-assurance sur la plateforme pour ce besoin. Voici ce que proposent "
                           "les assureurs classiques, et ce qu'il faut demander à l'agence.")
    assert "26 assurances correspondent" in text
    assert "332 sont écartés" not in text  # a plain request: the scarcity line is not the answer here


def test_scarcity_appears_once_across_a_four_turn_conversation(client):
    t1 = say(client, "Quelle assurance existe pour moi ? Je suis agricultrice à Kairouan, payée à la saison")
    sid = t1["session_id"]
    t2 = say(client, "La santé", sid)  # the answer to "what exists": the line, once
    t3 = say(client, "Et pour ma voiture, quelle assurance existe ?", sid)  # another recommendation: not again
    t4 = say(client, "Et pour ma maison ?", sid)
    replies = [t["reply_text"] for t in (t1, t2, t3, t4)]
    assert t2["offer_ids"] and t3["offer_ids"] and t4["offer_ids"]
    assert sum(r.count("332 sont écartés") for r in replies) == 1 and "332 sont écartés" in replies[1]


def test_scarcity_is_the_answer_in_the_no_match_case(client, finall):
    empty = envelope("recommend_products")
    empty["data"]["recommendations"] = []
    recommend_route(finall, envelope("recommend_micro_none"), empty)
    body = say(client, REQ_FR)  # not a "what exists" question, but nothing matched
    assert SCARCITY_FR in body["reply_text"] and "Voici ce que proposent" not in body["reply_text"]


def test_micro_results_of_another_category_only_also_fall_back(client, finall):
    only_credit_life = envelope("recommend_micro_farmer")
    only_credit_life["data"]["recommendations"] = only_credit_life["data"]["recommendations"][:2]
    recommend_route(finall, only_credit_life, envelope("recommend_products"))
    body = say(client, REQ_FR)
    assert body["offer_ids"] == [SAHTEK] and "Il n'y a pas de micro-assurance" in body["reply_text"]


def test_the_micro_pass_failing_is_not_reported_as_no_micro_insurance(client, finall):
    seen = []

    def route(body):
        seen.append(body)
        return envelope("error_invalid_category") if body.get("microinsurance") else envelope("recommend_products")
    finall.routes[("POST", "recommend/")] = route
    body = say(client, REQ_FR)
    assert body["offer_ids"] == [SAHTEK] and "micro-assurance" not in body["reply_text"]


# ------------------------------------------------------------------ credit-life needs a loan

def test_credit_life_is_never_recommended_without_a_loan(client, finall):
    recommend_route(finall, envelope("recommend_micro_none"), envelope("recommend_micro_farmer"))
    body = say(client, REQ_FR)
    assert body["offer_ids"] == [ENDA]  # the two borrower's insurances dropped, the order otherwise kept
    assert "J'ai laissé de côté 2 assurance(s) liée(s) à un prêt" in body["reply_text"]


def test_credit_life_with_a_loan_comes_with_its_precondition_first(client, finall):
    recommend_route(finall, envelope("recommend_micro_farmer"), envelope("recommend_products"))
    body = say(client, "Je cherche une assurance pour mon crédit, à Kairouan, agricultrice, revenus saisonniers")
    assert body["offer_ids"] == ["pr-test-contrat-emprunteur", "pr-test-carte-emprunteur"]
    text = body["reply_text"]
    pre = template.t("credit_life_pre", "fr")
    assert text.index(pre) < text.index("Pourquoi")  # stated before anything else about it


@pytest.mark.parametrize("message, loan", [
    ("j'ai un crédit en cours, je cherche une assurance santé", True), ("3andi kridi w n7eb ta2min sa77a", True),
    ("je rembourse un prêt", True), ("nkhalles fel a9sat", True), ("n7eb ta2min sa77a", False),
    ("Je cherche une assurance santé", False),
])
def test_a_loan_mention_is_read(message, loan):
    from assistant.knowledge import discovery
    assert bool(discovery.extract(message).loan) is loan


def test_a_loan_plus_a_named_category_is_that_category():
    assert vocab.category("j'ai un crédit en cours, je cherche une assurance santé") == "health"
    assert vocab.category("ta2min 3al kridi") == "credit-life"
    assert vocab.category("Je veux un crédit agricole de 3000 DT") is None  # a loan, not something to insure


def test_recommendation_drops_only_credit_life_without_a_loan():
    d = envelope("recommend_micro_farmer")["data"]
    r = products.Recommendation(ok=True, data=d, micro="regular", loan=False)
    assert [x["product_id"] for x in r.kept] == [ENDA]
    r = products.Recommendation(ok=True, data=d, micro="regular", loan=True)
    assert [x["product_id"] for x in r.kept] == [x["product_id"] for x in d["recommendations"]]


# ------------------------------------------------------------------ unreachable platform, local snapshot

def test_unreachable_with_no_snapshot_says_so(client, finall):
    finall.routes[("POST", "recommend/")] = httpx2.ConnectError("refused", request=httpx2.Request("POST", "http://x/"))
    body = say(client, REQ_FR)
    assert body["offer_ids"] == [] and body["reply_text"] == template.t("plateforme_indisponible", "fr")


def test_snapshot_answer_is_marked_with_its_timestamp(client, finall):
    say(client, REQ_FR)  # live: both passes written to the snapshot
    finall.routes[("POST", "recommend/")] = httpx2.ConnectError("refused", request=httpx2.Request("POST", "http://x/"))
    body = say(client, REQ_FR.replace("Je cherche", "Bonjour, je cherche"))
    assert body["offer_ids"] == [SAHTEK] and body["data_source"] == "cache" and body["data_snapshot_at"]
    assert "copie locale de la plateforme du" in body["reply_text"]


def test_offline_the_english_farmer_gets_the_snapshot_of_the_french_one(client, finall):
    say(client, REQ_FR)  # online in French: activity "agricultrice", stored under the segment "agriculteurs"
    finall.routes[("POST", "recommend/")] = httpx2.ConnectError("refused", request=httpx2.Request("POST", "http://x/"))
    sid = say(client, "Hello, I am a farmer in Kairouan and I am paid by season. What insurance is there for me?")["session_id"]
    body = say(client, "Health", sid)  # activity "agriculteur": another string, the same segment
    assert body["offer_ids"] == [SAHTEK] and body["data_source"] == "cache"
    assert "(Product data: local copy of the platform from" in body["reply_text"]


def test_offline_preloaded_demo_needs_no_rehearsal(client, finall):
    from assistant.finall import client as finall_client
    finall_client.prefetch()  # startup, online
    for k in list(finall.routes):
        finall.routes[k] = httpx2.ConnectError("refused", request=httpx2.Request("GET", "http://x/"))
    sid = say(client, "aslema, ana fella7a fel 9ayrawen w dakhli bel mousem. chnowa famma ta2min lia?")["session_id"]
    body = say(client, "sa77a", sid)
    assert body["offer_ids"] == [SAHTEK] and body["data_source"] == "cache"


# ------------------------------------------------------------------ out of the platform's scope

@pytest.mark.parametrize("message", ["n7eb kridi", "Je voudrais un crédit", "n7eb tawfir", "I want a loan"])
def test_credit_and_savings_are_not_platform_products(client, message):
    body = say(client, message)
    assert body["offer_ids"] == [] and "FinAll" in body["reply_text"]


def test_no_credit_category_exists():
    assert "credit" not in vocab.CATEGORY_CODES and "credit-life" in vocab.CATEGORY_CODES
    assert list(vocab.CATEGORY_CODES) == [c["code"] for c in envelope("get_reference_values")["data"]["categories"]]


# ------------------------------------------------------------------ discovery: order, codes, buttons

def test_questions_come_in_the_platform_order(client):
    t = say(client, "n7eb ta2min")
    assert t["reply_text"] == template.t("q_categorie", "arabizi")
    t = say(client, "sa77a", t["session_id"])
    assert t["reply_text"] == template.t("q_governorate", "arabizi")
    t = say(client, "Kairouan", t["session_id"])
    assert t["reply_text"] == template.t("q_activity", "arabizi")
    t = say(client, "fella7a", t["session_id"])
    assert t["reply_text"] == template.t("q_income_frequency", "arabizi")
    t = say(client, "bel mousem", t["session_id"])
    assert t["offer_ids"] == [SAHTEK]


def test_no_amount_is_ever_asked(client):
    sid, texts = None, []
    for m in ("n7eb ta2min", "sa77a", "Kairouan", "fella7a", "bel mousem"):
        b = say(client, m, sid)
        sid = b["session_id"]
        texts.append(b["reply_text"])
    assert not any("9addeh" in t or "combien" in t.lower() for t in texts)


@pytest.mark.parametrize("style", ["fr", "en", "ar", "arabizi"])
def test_every_button_parses_back_to_its_code(style):
    for code, label in template.CATEGORY_LABELS[style].items():
        assert vocab.category(label) == code, (style, label)
    assert all(vocab.activity(b) for b in template.ACTIVITY_BUTTONS[style])
    income = [vocab.income_frequency(b, answering=True) for b in template.INCOME_BUTTONS[style]]
    assert sorted(income) == sorted(vocab.INCOME_CODES), (style, income)


def test_the_24_governorates_keep_the_exact_spelling():
    names = CONTRACT["governorates_24"]
    assert list(vocab.GOVERNORATES) == names
    for name in names:
        assert vocab.governorate(name) == name
        assert vocab.governorate(vocab.fold(name)) == name  # accents and case tolerated on input
    assert vocab.governorate("fel 9ayrawen") == "Kairouan" and vocab.governorate("القيروان") == "Kairouan"


@pytest.mark.parametrize("answer, code", [("kol jem3a", "weekly"), ("kol chhar", "monthly"), ("bel mousem", "seasonal"),
                                          ("mouch 9ar", "irregular"), ("ça dépend", "irregular")])
def test_income_frequency_answers(answer, code):
    assert vocab.income_frequency(answer, answering=True) == code


def test_twelve_dinars_a_month_is_not_an_income_frequency():
    assert vocab.income_frequency("12 dinar fel chhar") is None
