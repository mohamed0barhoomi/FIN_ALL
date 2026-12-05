"""THE DEMO IS A TEST. Plays the stage conversations turn by turn through the real API, in every script.

Main story (FinAll platform): a farmer in Kairouan whose income comes by season asks what insurance exists for her;
the bot asks what she wants to protect; she says health; she gets the platform's recommendation (recommend_products,
in its order) with its reasons, its points to check including the quote request, its status and its source. Turn 4
(the nearest agency, find_agencies) comes with stage 4.

The platform is the stub of assistant/tests/finall_stub.py: the contract's REAL captured answer for exactly this
profile (Kairouan / agricultrice / seasonal / health -> pr-mae-sahtek). No Django needed.

Turn 2 is played two ways: typed, and the category button's own label as the UI sends it.

Second story (education, ours): what is a microcredit -> the notion; "I want one" -> credit is not on the platform,
said honestly. Third: why talk to you when I live in cash -> the avantage answer, then how to open a wallet.
"""

import pytest
from fastapi.testclient import TestClient

from assistant.api import app
from assistant.knowledge.store import load_notions
from assistant.settings import settings

EXPECTED_PRODUCT = "pr-mae-sahtek"
SOURCE_URL = "https://www.mae.tn/fr/particuliers/sante-individuelle"

STORY = {
    "arabizi": ("tn", "arabizi", [
        "aslema, ana fella7a fel 9ayrawen w dakhli bel mousem. chnowa famma ta2min lia?",
        "sa77a",
    ]),
    "derja_arabic": ("tn", "arabic", [
        "سلام، أنا فلاحة في القيروان ودخلي بالموسم. شنوة فما تأمين ليا؟",
        "الصحة",
    ]),
    "francais": ("fr", "latin", [
        "Bonjour, je suis agricultrice à Kairouan et mes revenus sont saisonniers. Quelle assurance existe pour moi ?",
        "La santé",
    ]),
    "english": ("en", "latin", [
        "Hello, I am a farmer in Kairouan and I am paid by season. What insurance is there for me?",
        "Health",
    ]),
}
# What the recommendation must carry, in the visitor's language.
QUOTE = {"arabizi": "otlob devis", "derja_arabic": "اطلب تسعيرة", "francais": "demandez un devis à l'agence",
         "english": "ask the agency for a quote"}
STATUS = {"arabizi": "Tsabbet fel ma3loumet hedhi fel agence", "derja_arabic": "يلزم تتثبّت منها في الوكالة",
          "francais": "Informations à confirmer à l'agence", "english": "Information to confirm at the agency"}
REASON = {"arabizi": "Famma 2 agence M A E fi wileytek (Kairouan)", "derja_arabic": "فما 2 وكالة M A E في ولايتك (Kairouan)",
          "francais": "2 agences M A E dans votre gouvernorat (Kairouan)",
          "english": "2 M A E agencies in your governorate (Kairouan)"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "show_fictitious", True)
    return TestClient(app)


def _say(client, message, session_id):
    r = client.post("/assistant/chat", json={"message": message, "session_id": session_id})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["reply_text"].strip(), f"empty reply to {message!r}"
    assert body["provider"] == "template"
    return body


@pytest.mark.parametrize("turn2", ["typed", "button"])
@pytest.mark.parametrize("demo", list(STORY))
def test_demo_farmer_story(client, finall, demo, turn2):
    lang, script, (ask, health) = STORY[demo]

    # Turn 1 — what insurance exists for me? -> she said where, what she does and how she is paid: one question
    # left, what to protect, with the platform's 8 categories as buttons.
    t1 = _say(client, ask, None)
    sid = t1["session_id"]
    assert (t1["lang"], t1["script"]) == (lang, script)
    assert t1["offer_ids"] == [] and t1["notion_ids"] == [] and len(t1["choices"]) == 8
    assert t1["reply_text"].count("?") + t1["reply_text"].count("؟") == 1

    # Turn 2 — health (typed, or the button) -> the platform's recommendation, in its order
    answer = health if turn2 == "typed" else next(c for c in t1["choices"] if c == t1["choices"][0])
    t3 = _say(client, answer, sid)
    assert (t3["lang"], t3["script"]) == (lang, script)
    assert t3["offer_ids"] == [EXPECTED_PRODUCT] and t3["notion_ids"] == [] and t3["fictif_ids"] == []
    assert [p["id"] for p in t3["products"]] == [EXPECTED_PRODUCT] and t3["data_source"] == "live"
    text = t3["reply_text"]
    assert REASON[demo] in text, "its reasons, from the platform"
    assert QUOTE[demo] in text, "its points to check, including the quote request"
    assert STATUS[demo] in text, "status incomplete: confirm at the agency"
    assert SOURCE_URL in text, "always its source"
    assert "26" in text and "312" in text, "the platform's own counts"

    # What was sent: exactly her profile, the platform's codes, micro-insurance first. ("farmer" has no gender in
    # English: "agriculteur"; the platform derives the same segment, agriculteurs.)
    sent = [q["body"] for q in finall.requests if q["path"] == "recommend/"]
    activity = "agriculteur" if demo == "english" else "agricultrice"
    assert sent[-1] == {"category": "health", "governorate": "Kairouan", "activity": activity,
                        "income_frequency": "seasonal", "limit": 3}
    assert sent[0] == {**sent[-1], "microinsurance": True} and len(sent) == 2


# ------------------------------------------------------------------ education stays ours

EDU = {
    "arabizi": ("aslema, el banka rafdhetli el kridi. chnowa el microcrédit?", "behi, n7eb wa7ed"),
    "derja_arabic": ("سلام، البنك رفضلي الكريدي. شنوة هو الكريدي الصغير؟", "باهي، نحب واحد"),
    "francais": ("Bonjour, ma banque a refusé mon crédit. Qu'est-ce qu'un microcrédit ?",
                 "D'accord, je voudrais en demander un"),
    "english": ("Hello, my bank refused my loan. What is a microcredit?", "OK, I would like one"),
}


@pytest.mark.parametrize("demo", list(EDU))
def test_demo_credit_is_explained_not_sold(client, demo):
    ask, want = EDU[demo]
    lang, script = STORY[demo][:2]
    t1 = _say(client, ask, None)
    assert (t1["lang"], t1["script"]) == (lang, script)
    assert t1["notion_ids"] == ["NOT-001"] and t1["offer_ids"] == []
    t2 = _say(client, want, t1["session_id"])
    assert (t2["lang"], t2["script"]) == (lang, script)
    assert t2["offer_ids"] == [] and "FinAll" in t2["reply_text"], "credit is not on the platform: said so"


WHY = {
    "arabizi": ("3lech nahki m3akom, ena nekhdem bel cash", "w kifech na3mel wallet?"),
    "derja_arabic": ("علاش نحكي معاكم، أنا نخدم بالكاش", "وكيفاش نعمل محفظة؟"),
    "francais": ("Pourquoi je vous parlerais, je travaille en liquide", "Et comment j'ouvre un wallet ?"),
    "english": ("Why should I talk to you, I work in cash", "And how do I open a wallet?"),
}
FIELD = {"arabizi": "arabizi", "derja_arabic": "derja_ar", "francais": "fr", "english": "fr"}
CASH_RESPECT = {"arabizi": "El cash 3andou mzeyeh", "derja_arabic": "الكاش عندو مزاياه",
                "francais": "Le liquide a de vrais avantages", "english": "Cash has real strengths"}


@pytest.mark.parametrize("demo", list(WHY))
def test_demo_cash_avantage_then_wallet_notion(client, demo):
    why, how_wallet = WHY[demo]
    lang, script = STORY[demo][:2]
    fiches = {f.id: f for f in load_notions()}
    field = FIELD[demo]
    t1 = _say(client, why, None)
    assert (t1["lang"], t1["script"]) == (lang, script)
    assert t1["notion_ids"] == ["AVA-001"] and t1["offer_ids"] == []  # no product inside an avantage
    av, text = fiches["AVA-001"], t1["reply_text"]
    gain, cout = getattr(av.gain, field), getattr(av.cout, field)
    assert text.index(CASH_RESPECT[demo]) < text.index(gain) < text.index(cout), "cash first, then gain, then cost"
    assert getattr(av.etape, field) in text, "an avantage answer gives one concrete next step"
    t2 = _say(client, how_wallet, t1["session_id"])
    assert (t2["lang"], t2["script"]) == (lang, script)
    assert t2["notion_ids"] == ["NOT-003"] and t2["offer_ids"] == []
    assert getattr(fiches["NOT-003"].etape, field) in t2["reply_text"]
