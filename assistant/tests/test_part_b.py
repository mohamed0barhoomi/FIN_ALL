"""Part B: conversation bugs from the live run (B1), the avantage fiche type (B2), tone rules (B3)."""

import json

import pytest
from fastapi.testclient import TestClient

from assistant.api import app
from assistant.guard.validate import Rejected, _PRESSURE_RE, validate
from assistant.knowledge import discovery, store
from assistant.knowledge.store import NOTIONS_FILE, Need, Notion, Offre, filter_offres, load_offres
from assistant.providers import template
from assistant.providers.base import ModelOutput
from assistant.settings import settings


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "show_fictitious", True)
    return TestClient(app)


def say(client, message, sid=None, **extra):
    r = client.post("/assistant/chat", json={"message": message, "session_id": sid, **extra})
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture
def two_insurances(monkeypatch):
    """A second kind of insurance, so "what do you want to protect?" has two buttons and is really asked."""
    base = json.loads(store.OFFRES_FILE.read_text(encoding="utf-8"))[0]
    extra = Offre.model_validate({**base, "id": "OFF-901", "nom": "Démo Habitation", "type": "assurance_habitation",
                                  "public_cible": []})
    offres, rejects = store._offres_loaded()
    monkeypatch.setattr(store, "_offres_loaded", lambda: ((*offres, extra), rejects))


NEVER_UNDERSTOOD = ("Ma fhemtekch", "ما فهمتكش", "pas bien compris", "did not quite understand")


# ------------------------------------------------------------------ B1: greetings

@pytest.mark.parametrize("message", ["Salam aleikoum", "salam", "salem", "assalam alaykoum", "slm", "3aslema",
                                     "Aslema", "Salam alikoum!"])
def test_tunisian_greeting_is_greeted_in_tunisian(client, message):
    body = say(client, message)
    assert (body["lang"], body["script"]) == ("tn", "arabizi")
    assert body["reply_text"] == template.t("greet", "arabizi") and body["choices"]


def test_arabic_greeting(client):
    body = say(client, "سلام عليكم")
    assert body["script"] == "arabic" and body["reply_text"] == template.t("greet", "ar")


def test_greeting_with_a_french_request_stays_french(client):
    body = say(client, "Salam, je voudrais un crédit pour mon atelier")
    assert body["lang"] == "fr" and "?" in body["reply_text"]


def test_greeting_with_a_request_is_a_request(client):
    body = say(client, "salam, n7eb kridi")
    assert body["lang"] == "tn" and "9addeh" in body["reply_text"]


# ------------------------------------------------------------------ B1: never the same question twice in a row

def test_question_is_never_repeated_identically(client, two_insurances):
    t1 = say(client, "n7eb ta2min")
    assert t1["reply_text"] == template.t("q_assurance_quoi", "arabizi") and len(t1["choices"]) == 2
    t2 = say(client, "ta2min", t1["session_id"])  # the live bug: the same question came back
    assert t2["reply_text"] != t1["reply_text"]
    assert template.MISSING_LABELS["arabizi"]["assurance_quoi"] in t2["reply_text"]  # names what is missing
    assert t2["choices"] == t1["choices"]  # with the buttons attached
    t3 = say(client, "ta2min", t1["session_id"])
    assert t3["reply_text"] not in (t2["reply_text"], t1["reply_text"]) and t3["offer_ids"]  # recommend instead


def test_type_question_alternates_and_never_repeats(client):
    t1 = say(client, "ana 7rayfi")
    texts = [t1["reply_text"]]
    for _ in range(3):
        texts.append(say(client, "blablou", t1["session_id"])["reply_text"])
    assert all(a != b for a, b in zip(texts, texts[1:]))


# ------------------------------------------------------------------ B1: a free answer is an answer

@pytest.mark.parametrize("answer, quoted", [("pc", "pc"), ("nheb nehmi l pc", "pc"), ("ma voiture", "voiture")])
def test_free_text_answer_to_a_pending_question_is_the_answer(client, two_insurances, answer, quoted):
    t1 = say(client, "n7eb ta2min")
    t2 = say(client, answer, t1["session_id"])
    assert not any(w in t2["reply_text"] for w in NEVER_UNDERSTOOD)
    assert quoted in t2["reply_text"] and template.t("no_match", "arabizi", what="").split()[0] in t2["reply_text"]
    assert t2["offer_ids"], "then: here is what we do have"


@pytest.mark.parametrize("message, lang, quoted", [("nheb nehmi l pc", "tn", "pc"),
                                                   ("Je veux assurer ma voiture", "fr", "voiture"),
                                                   ("I want to insure my phone", "en", "phone")])
def test_protect_x_with_no_question_pending_is_answered_honestly(client, message, lang, quoted):
    body = say(client, message)
    assert body["lang"] == lang and quoted in body["reply_text"]
    assert not any(w in body["reply_text"] for w in NEVER_UNDERSTOOD)


@pytest.mark.parametrize("message, what", [
    ("n7eb kridi bech nebda machrou3 fel fla7a b 3000 dinar", "el fla7a"),
    ("Je veux un crédit agricole de 3000 DT", "l'agriculture"),
])
def test_no_match_names_what_the_catalogue_does_not_cover(client, message, what):
    body = say(client, message)
    assert what in body["reply_text"] and body["offer_ids"] == ["OFF-002"]  # and what exists without it


def test_no_match_with_nothing_in_the_family(client):
    body = say(client, "n7eb tawfir")  # the samples have no savings offer at all
    for _ in range(3):
        if body["offer_ids"] or body["choices"] and "tawfir" in body["choices"]:
            break
        body = say(client, "20 dinar", body["session_id"])
    assert not any(w in body["reply_text"] for w in NEVER_UNDERSTOOD) and body["offer_ids"] == []


# ------------------------------------------------------------------ B2: the avantage fiche type

def _avantage(**over):
    base = next(n for n in json.loads(NOTIONS_FILE.read_text(encoding="utf-8")) if n["id"] == "AVA-001")
    return {**base, **over}


@pytest.mark.parametrize("change, error", [
    ({"cout": None}, "gain and cout"),
    ({"gain": None}, "gain and cout"),
    ({"cout": {"fr": "", "derja_ar": "x", "arabizi": "x"}}, "at least 1 character"),
    ({"id": "NOT-099"}, "AVA-"),
])
def test_an_avantage_without_its_cost_cannot_load(change, error):
    with pytest.raises(Exception) as e:
        Notion.model_validate(_avantage(**change))
    assert error in str(e.value)


def test_a_one_sided_avantage_is_rejected_at_load(tmp_path, monkeypatch):
    bad = _avantage(id="AVA-777")
    del bad["cout"]
    path = tmp_path / "notions.json"
    path.write_text(json.dumps([_avantage(), bad], ensure_ascii=False), encoding="utf-8")
    valid, rejects = store._load(path, Notion)
    assert [n.id for n in valid] == ["AVA-001"] and rejects[0].id == "AVA-777"


def test_notion_fields_stay_apart():
    notion = next(n for n in json.loads(NOTIONS_FILE.read_text(encoding="utf-8")) if n["id"] == "NOT-001")
    with pytest.raises(Exception, match="avantage"):
        Notion.model_validate({**notion, "gain": _avantage()["gain"]})
    with pytest.raises(Exception, match="NOT-"):
        Notion.model_validate({**notion, "id": "AVA-500"})
    assert Notion.model_validate(_avantage(pour_qui=None)).pour_qui is None  # pour_qui is optional


@pytest.mark.parametrize("message", [
    "chnowa nestafed?", "ch3andi feha", "3lech", "3alech n7el compte", "7achti b wallet?", "khir wala cash?",
    "cash wala wallet", "wa9tech lezem compte?",
    "شنوة نستفيد؟", "علاش نحل حساب؟", "خير ولا الكاش؟", "كاش ولا محفظة؟", "شنية الفايدة؟",
    "pourquoi un wallet ?", "quel intérêt ?", "qu'est-ce que ça m'apporte ?", "ça sert à quoi ?", "cash ou wallet ?",
    "espèces ou carte ?",
    "why should I?", "what do I gain?", "what's the point?", "cash or wallet?",
])
def test_avantage_intent_keywords(message):
    ex = discovery.extract(message)
    assert discovery.classify_turn(message, ex, pending=None, topic=None, notions=[]) == "avantage"


def test_avantage_beats_besoin():
    m = "3lech n7eb kridi b 3000 dinar?"
    ex = discovery.extract(m)
    assert ex.has_amount and discovery.classify_turn(m, ex, pending=None, topic=None, notions=[]) == "avantage"


@pytest.mark.parametrize("style", ["fr", "en", "ar", "arabizi"])
def test_avantage_answer_always_carries_its_cost_and_never_an_offer_alone(style):
    av = next(n for n in store.load_notions() if n.id == "AVA-002")  # no etape, no pour_qui
    r = template.avantage_reply(av, None, style)
    field = {"fr": "fr", "en": "fr", "ar": "derja_ar", "arabizi": "arabizi"}[style]
    text = r.reply_text
    assert text.index(getattr(av.gain, field)) < text.index(getattr(av.cout, field))
    assert text.rstrip().endswith(template.t("step_ask", style))  # a next step even with no etape and no offer
    assert r.offer_ids == [] and r.notion_ids == ["AVA-002"]


def test_avantage_and_notion_searches_stay_apart():
    assert [n.id for n in store.search_notions("wallet", show_fictitious=True)] == ["NOT-003"]
    assert [n.id for n in store.search_notions("wallet", show_fictitious=True, kind="avantage")] == ["AVA-001"]


def test_no_avantage_fiche_is_said_honestly(client):
    body = say(client, "3lech nekhou kridi?")
    assert body["notion_ids"] == [] and body["offer_ids"] == []
    assert body["reply_text"] == template.t("avantage_sans_fiche", "arabizi")


# ------------------------------------------------------------------ cash as a need

def test_cash_need_excludes_only_offers_that_refuse_cash():
    offres = list(load_offres())
    no_cash = offres[0].model_copy(update={"id": "OFF-950", "paiement_cash": False})
    unknown = offres[0].model_copy(update={"id": "OFF-951", "paiement_cash": None})
    pool = [offres[0], no_cash, unknown]
    got = [o.id for o in filter_offres(Need(type="assurance", cash=True), pool, show_fictitious=True)]
    assert got == ["OFF-001", "OFF-951"]  # a field not filled never excludes; the stated "yes" ranks first
    assert len(filter_offres(Need(type="assurance"), pool, show_fictitious=True)) == 3


# ------------------------------------------------------------------ B3: tone

def test_no_template_string_carries_pressure_or_commitment():
    from assistant.guard.validate import _COMMITMENT_RE
    for key, table in template.T.items():
        for style, text in table.items():
            assert not _PRESSURE_RE.search(text), (key, style, text)
            assert not _COMMITMENT_RE.search(text), (key, style, text)


@pytest.mark.parametrize("text", ["Vous devriez ouvrir un wallet.", "You should open a wallet now.",
                                  "Lazem t7el compte.", "لازمك تحل حساب.", "Ne ratez pas cette offre."])
def test_validator_rejects_pressure_wording(text):
    with pytest.raises(Rejected) as e:
        validate(ModelOutput(reply_text=text), style="fr", offers=[], notions=[], need=None)
    assert e.value.reason == "pressure_wording"


@pytest.mark.parametrize("message", ["n7eb kridi b 3000 dinar", "je veux un crédit de 3000 DT", "famma ta2min?"])
def test_every_recommendation_ends_with_a_concrete_next_step(client, message):
    body = say(client, message)
    assert body["offer_ids"]
    offer = next(o for o in load_offres() if o.id == body["offer_ids"][0])
    last = body["reply_text"].strip().split("\n")[-1]
    assert offer.institution in last and offer.pieces[0] in last


# ------------------------------------------------------------------ a single button is never a silent assumption

def test_named_object_the_single_option_does_not_cover_gets_the_honest_no_match(client):
    """The live run: the only insurance is health. Skipping the question must not answer about health."""
    assert len(template.assurance_choices("arabizi", True)) == 1  # the case the guard is for
    body = say(client, "n7eb assurance voiture")
    assert "voiture" in body["reply_text"]
    assert template.t("no_match", "arabizi", what="").split()[0] in body["reply_text"]
    assert not any(w in body["reply_text"] for w in NEVER_UNDERSTOOD)


@pytest.mark.parametrize("message, named", [
    ("n7eb assurance voiture", "voiture"), ("ta2min 3la el karhba", "karhba"), ("I want car insurance", "car"),
    ("Je cherche une assurance pour ma voiture", "voiture"), ("تأمين كرهبة", "كرهبة"),
    ("famma ta2min ne9dar nkhalles bel cash?", None), ("فما تأمين نجم نخلصو بالكاش؟", None),
    ("Is there an insurance I can pay in cash?", None), ("n7eb ta2min b 50 dinar", None), ("n7eb ta2min", None),
])
def test_what_the_visitor_names_next_to_insurance(message, named):
    assert discovery.extract(message).sous_type == named


def test_nothing_named_still_skips_the_single_button(client):
    assert say(client, "famma ta2min?")["offer_ids"] == ["OFF-001"]


# ------------------------------------------------------------------ keyword glued inside a longer token (STT fusion)

@pytest.mark.parametrize("message", [
    "نفكريدي",   # the real case: نحب كريدي fused by speech-to-text, prefix "نف"
    "بالكريدي",  # prefix "بال": 3 characters, all clitics
    "nkridi",    # typed Arabizi fusion, prefix "n"
])
def test_keyword_at_the_end_of_a_fused_token_resolves(message):
    assert discovery.extract(message).type == "credit"


def test_fused_token_finds_the_notion_too():
    assert [n.id for n in store.search_notions("نفكريدي", show_fictitious=True)] == ["NOT-001"]


def test_exact_match_wins_over_a_substring_match():
    assert discovery.extract("ta2min nfkridi").type == "assurance"  # exact "ta2min" beats "kridi" inside "nfkridi"


@pytest.mark.parametrize("message", [
    "interpretation",  # "pret" (4 letters) is too short a keyword to match inside a word
    "vitamines",       # contains "tamin" but does not END with it
    "accreditation",   # contains "credit" but does not END with it
    "كريديتهم",        # contains كريدي but ends in something else (تهم)
    "حكريدي",          # ends with كريدي, but ح is not a clitic or verbal prefix
    "akridi",          # ends with kridi, but "a" is not in the Latin prefix set (n t y w b l f m)
])
def test_keyword_inside_an_unrelated_word_never_matches(message):
    assert discovery.extract(message).type is None
