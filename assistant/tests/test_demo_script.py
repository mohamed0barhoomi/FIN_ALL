"""THE DEMO IS A TEST. Plays the stage conversations turn by turn through the real API, in every script.

Main story (Part B, the content pivot): someone living in cash asks why they should talk to us -> an avantage answer
(what cash is good for, the gain, the cost, a next step, at most one offer); asks how to open a wallet -> the notion,
with which papers and where to go; asks for an insurance they can pay in cash -> an offer with its source and the cash
field; says an amount as words -> it resolves.

Second story (kept from Phase 3): a woman whose bank refused her credit asks what a microcredit is, says she wants
one, answers the amount question, and gets a recommendation with its source.

It runs on the sample fiches (SHOW_FICTITIOUS forced on here). When the real fiches replace the samples,
update EXPECTED_OFFER below to the real microcredit fiche id — and keep this test green until the demo.

Turn 3 is played three ways, because nobody answers "how much?" with the unit: the amount with its unit,
the bare number (as a visitor types it), and the choice button's own label (as a visitor taps it).
"""

import pytest
from fastapi.testclient import TestClient

from assistant.api import app
from assistant.knowledge.store import load_offres
from assistant.settings import settings

EXPECTED_NOTION = "NOT-001"
EXPECTED_OFFER = "OFF-002"

DEMOS = {
    "arabizi": ("tn", "arabizi", [
        "aslema, el banka rafdhetli el kridi. chnowa el microcrédit?",
        "behi, n7eb wa7ed",
        "3000 dinar",
    ]),
    "derja_arabic": ("tn", "arabic", [
        "سلام، البنك رفضلي الكريدي. شنوة هو الكريدي الصغير؟",
        "باهي، نحب واحد",
        "3000 دينار",
    ]),
    "francais": ("fr", "latin", [
        "Bonjour, ma banque a refusé mon crédit. Qu'est-ce qu'un microcrédit ?",
        "D'accord, je voudrais en demander un",
        "3000 dinars",
    ]),
    "english": ("en", "latin", [
        "Hello, my bank refused my loan. What is a microcredit?",
        "OK, I would like one",
        "3000 dinars",
    ]),
}
# Turn 3 as typed with no unit: plain digits, Arabic-Indic digits, "mille".
BARE_AMOUNT = {"arabizi": "3000", "derja_arabic": "٣٠٠٠", "francais": "3 mille", "english": "3000"}
FICTIF_MARK = {"arabizi": "[mithel wahmi]", "derja_arabic": "[مثال وهمي]", "francais": "[exemple fictif]",
               "english": "[fictitious example]"}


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


@pytest.mark.parametrize("turn3", ["with_unit", "bare_number", "button"])
@pytest.mark.parametrize("demo", list(DEMOS))
def test_demo_conversation(client, demo, turn3):
    lang, script, (ask_notion, want_one, amount) = DEMOS[demo]

    # Turn 1 — what is a microcredit? -> the credit notion, with its source, and a follow-up offer
    t1 = _say(client, ask_notion, None)
    sid = t1["session_id"]
    assert (t1["lang"], t1["script"]) == (lang, script)
    assert t1["notion_ids"] == [EXPECTED_NOTION] and t1["offer_ids"] == []
    assert t1["choices"], "turn 1 must offer to look for an offer"

    # Turn 2 — "I want one" (no product word: the type comes from the notion just explained) -> amount question
    t2 = _say(client, want_one, sid)
    assert (t2["lang"], t2["script"]) == (lang, script)
    assert t2["offer_ids"] == [] and t2["notion_ids"] == []
    assert t2["choices"], "the amount question must offer buttons"

    # Turn 3 — the amount -> one recommendation, with its source and the fictitious marker
    if turn3 == "bare_number":
        amount = BARE_AMOUNT[demo]
    elif turn3 == "button":
        # The middle button, exactly as the UI sends it (samples: 500 / 3000 / 5000). The buttons are drawn from the
        # catalogue, so with the real fiches check which offer the middle one leads to when updating EXPECTED_OFFER.
        amount = t2["choices"][len(t2["choices"]) // 2]
    t3 = _say(client, amount, sid)
    assert (t3["lang"], t3["script"]) == (lang, script)
    assert t3["offer_ids"] == [EXPECTED_OFFER] and t3["notion_ids"] == []
    offer = next(o for o in load_offres() if o.id == EXPECTED_OFFER)
    assert offer.source.titre in t3["reply_text"], "the recommendation must cite its source"
    assert offer.institution in t3["reply_text"]
    if offer.fictif:
        assert t3["fictif_ids"] == [EXPECTED_OFFER]
        assert FICTIF_MARK[demo] in t3["reply_text"]


# ------------------------------------------------------------------ main story (Part B)

EXPECTED_AVANTAGE = "AVA-001"
EXPECTED_WALLET_OFFER = "OFF-003"
EXPECTED_WALLET_NOTION = "NOT-003"
EXPECTED_CASH_OFFER = "OFF-001"

STORY = {
    "arabizi": ("tn", "arabizi", [
        "3lech nahki m3akom, ena nekhdem bel cash",
        "w kifech na3mel wallet?",
        "famma ta2min ne9dar nkhalles bel cash?",
        "khamsa miya dinar",
    ]),
    "derja_arabic": ("tn", "arabic", [
        "علاش نحكي معاكم، أنا نخدم بالكاش",
        "وكيفاش نعمل محفظة؟",
        "فما تأمين نجم نخلصو بالكاش؟",
        "خمسة مية دينار",
    ]),
    "francais": ("fr", "latin", [
        "Pourquoi je vous parlerais, je travaille en liquide",
        "Et comment j'ouvre un wallet ?",
        "Est-ce qu'il y a une assurance que je peux payer en espèces ?",
        "cinq cents dinars",
    ]),
    "english": ("en", "latin", [
        "Why should I talk to you, I work in cash",
        "And how do I open a wallet?",
        "Is there an insurance I can pay in cash?",
        "five hundred dinars",
    ]),
}
# Turn 4 as digits with the unit, and as a bare number (no question pending: the product being discussed decides).
DIGITS_AMOUNT = {"arabizi": "500 dinar", "derja_arabic": "500 دينار", "francais": "500 dinars", "english": "500 dinars"}
BARE_AMOUNT_4 = {"arabizi": "500", "derja_arabic": "٥٠٠", "francais": "500", "english": "500"}
FIELD = {"arabizi": "arabizi", "derja_arabic": "derja_ar", "francais": "fr", "english": "fr"}
CASH_FIELD = {"arabizi": "El khlas bel cash: ey", "derja_arabic": "الخلاص بالكاش: إيه",
              "francais": "Paiement en espèces : oui", "english": "Cash payment: yes"}
CASH_RESPECT = {"arabizi": "El cash 3andou mzeyeh", "derja_arabic": "الكاش عندو مزاياه",
                "francais": "Le liquide a de vrais avantages", "english": "Cash has real strengths"}


@pytest.mark.parametrize("turn4", ["spoken", "digits", "bare_number"])
@pytest.mark.parametrize("demo", list(STORY))
def test_demo_story_cash_to_offer(client, demo, turn4):
    from assistant.knowledge.store import load_notions
    lang, script, (why, how_wallet, cash_insurance, amount) = STORY[demo]
    fiches = {f.id: f for f in (*load_notions(), *load_offres())}
    field = FIELD[demo]

    # Turn 1 — "why should I, I live in cash" -> avantage: cash respected first, gain, then cost, next step, one offer
    t1 = _say(client, why, None)
    sid = t1["session_id"]
    assert (t1["lang"], t1["script"]) == (lang, script)
    assert t1["notion_ids"] == [EXPECTED_AVANTAGE] and t1["offer_ids"] == [EXPECTED_WALLET_OFFER]
    av, text = fiches[EXPECTED_AVANTAGE], t1["reply_text"]
    gain, cout = getattr(av.gain, field), getattr(av.cout, field)
    assert text.index(CASH_RESPECT[demo]) < text.index(gain) < text.index(cout), "cash first, then gain, then cost"
    assert getattr(av.etape, field) in text, "an avantage answer gives one concrete next step"
    assert text.index(cout) < text.index(fiches[EXPECTED_WALLET_OFFER].nom), "the offer comes last, never alone"
    assert av.source.titre in text and FICTIF_MARK[demo] in text

    # Turn 2 — "how do I open a wallet?" -> the notion, with which papers and where to go
    t2 = _say(client, how_wallet, sid)
    assert (t2["lang"], t2["script"]) == (lang, script)
    assert t2["notion_ids"] == [EXPECTED_WALLET_NOTION] and t2["offer_ids"] == []
    assert getattr(fiches[EXPECTED_WALLET_NOTION].etape, field) in t2["reply_text"]

    # Turn 3 — "an insurance I can pay in cash?" -> the offer, with its source and the cash field
    t3 = _say(client, cash_insurance, sid)
    assert (t3["lang"], t3["script"]) == (lang, script)
    assert t3["offer_ids"] == [EXPECTED_CASH_OFFER] and t3["notion_ids"] == []
    offer = fiches[EXPECTED_CASH_OFFER]
    assert offer.source.titre in t3["reply_text"] and offer.institution in t3["reply_text"]
    assert CASH_FIELD[demo] in t3["reply_text"]
    if offer.fictif:
        assert t3["fictif_ids"] == [EXPECTED_CASH_OFFER] and FICTIF_MARK[demo] in t3["reply_text"]

    # Turn 4 — the amount (as words, as digits, as a bare number) -> resolves to the same offer, no question
    amount = {"spoken": amount, "digits": DIGITS_AMOUNT[demo], "bare_number": BARE_AMOUNT_4[demo]}[turn4]
    t4 = _say(client, amount, sid)
    assert (t4["lang"], t4["script"]) == (lang, script)
    assert t4["offer_ids"] == [EXPECTED_CASH_OFFER] and t4["choices"] == []
