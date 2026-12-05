"""Amounts adapter (the visitor's own amounts, never a product filter), notion fiches, notion search, facts pack.
Products are the FinAll platform's: see test_finall_flow.py."""

import json

import pytest
from pydantic import ValidationError

from assistant.knowledge import store
from assistant.knowledge.amounts import bare_amount, extract_amounts
from functools import partial

from assistant.knowledge.store import NOTIONS_FILE, FactsPack, Need, Notion, load_notions
from assistant.settings import Settings

# The samples are fictitious: every lookup states the flag explicitly, never relying on SHOW_FICTITIOUS.
search_notions = partial(store.search_notions, show_fictitious=True)


# ------------------------------------------------------------------ amounts (the four STATE.md sentences)

def test_amount_prime_par_mois_is_monthly_not_m2():
    a = extract_amounts("prime 12 dinars par mois")
    assert (a.montant_mensuel_dt, a.montant_total_dt, a.duree_mois) == (12, None, None)


def test_amount_slash_mois_is_monthly_not_m2():
    a = extract_amounts("assurance sante 25 DT/mois")
    assert (a.montant_mensuel_dt, a.montant_total_dt, a.duree_mois) == (25, None, None)


def test_amount_fel_chhar_is_monthly_not_total():
    a = extract_amounts("najem nkhalles 300 dinar fel chhar")
    assert (a.montant_mensuel_dt, a.montant_total_dt, a.duree_mois) == (300, None, None)


def test_amount_credit_total_with_duration():
    a = extract_amounts("crédit de 10 000 DT sur 24 mois")
    assert (a.montant_total_dt, a.montant_mensuel_dt, a.duree_mois) == (10000, None, 24)


def test_amounts_never_expose_square_metres():
    a = extract_amounts("prix 500 DT/m2")
    assert set(a.model_dump()) == {"montant_total_dt", "montant_mensuel_dt", "duree_mois", "periodicite_autre",
                                   "interpretation_mode", "needs_confirmation", "confirm_slot", "alternatives"}
    assert all(not v for v in a.model_dump().values())


@pytest.mark.parametrize("text", [
    "prime chahria 20 dinar", "prime chahri 20 dinar", "prime chhari 20 dinar",
    "prime shahri 20 dinar", "prime shahria 20 dinar", "prime ch-hari 20 dinar",
    "20 dinar chahria", "20 dinar shahri", "20 dinar ch-hari",
])
def test_arabizi_monthly_adjective(text):
    a = extract_amounts(text)
    assert (a.montant_mensuel_dt, a.montant_total_dt, a.periodicite_autre) == (20, None, None)


@pytest.mark.parametrize("text, period", [
    ("100 dinar fel semaine", "semaine"),
    ("500 dinar kol 3 chhour", "trimestre"),
    ("1200 dinar fel 3am", "annee"),
    ("12 dinars par an", "annee"),
])
def test_other_periodicity_fills_neither_amount(text, period):
    a = extract_amounts(text)
    assert (a.montant_total_dt, a.montant_mensuel_dt, a.periodicite_autre) == (None, None, period)


def test_frequency_is_not_a_duration():
    a = extract_amounts("60 DT tous les 3 mois")
    assert (a.montant_total_dt, a.montant_mensuel_dt, a.duree_mois, a.periodicite_autre) == (None, None, None, "trimestre")


def test_month_name_is_not_a_periodicity():
    assert extract_amounts("10 000 DT mois de mars").montant_total_dt == 10000


# ------------------------------------------------------------------ sample fiches: integrity

def test_samples_load_and_are_fictitious():
    notions = load_notions()
    assert len([n for n in notions if n.type == "notion"]) == 3
    assert {n.id for n in notions if n.type == "avantage"} == {"AVA-001", "AVA-002"}
    for f in notions:
        assert f.fictif is True, f.id
        assert f.source.titre and f.source.date, f.id
        assert not f.source.url, f"{f.id}: a fictitious fiche must not carry a real-looking URL"


def test_offres_file_is_gone():
    # Products are the platform's (recommend_products): we keep no product list of our own.
    assert not (store.KNOWLEDGE_DIR / "offres.json").exists()
    assert not hasattr(store, "load_offres") and not hasattr(store, "filter_offres")


def test_no_notion_names_a_product_or_a_price():
    for n in load_notions():
        text = json.dumps(n.model_dump(mode="json"), ensure_ascii=False)
        assert "OFF-" not in text and "prime_dt" not in text, n.id


def test_fiche_without_source_is_rejected():
    entry = json.loads(NOTIONS_FILE.read_text(encoding="utf-8"))[0]
    del entry["source"]
    with pytest.raises(ValidationError):
        Notion.model_validate(entry)


def test_misspelled_fiche_key_is_rejected():
    entry = json.loads(NOTIONS_FILE.read_text(encoding="utf-8"))[0]
    entry["resume_frr"] = entry.pop("resume_fr")
    with pytest.raises(ValidationError):
        Notion.model_validate(entry)


# ------------------------------------------------------------------ loading degrades, never dies

def _write(path, fiches):
    path.write_text(json.dumps(fiches, ensure_ascii=False), encoding="utf-8")
    return path


def test_one_broken_fiche_costs_one_fiche(tmp_path):
    good, broken = json.loads(NOTIONS_FILE.read_text(encoding="utf-8"))[:2]
    broken["resume_frr"] = broken.pop("resume_fr")
    valid, rejects = store._load(_write(tmp_path / "notions.json", [good, broken]), Notion)
    assert [o.id for o in valid] == [good["id"]]
    assert [r.id for r in rejects] == [broken["id"]]
    assert "resume_frr" in rejects[0].reason


def test_duplicate_id_rejects_every_copy(tmp_path):
    a, b, c = json.loads(NOTIONS_FILE.read_text(encoding="utf-8"))[:3]
    b["id"] = a["id"]
    valid, rejects = store._load(_write(tmp_path / "notions.json", [a, b, c]), Notion)
    assert [o.id for o in valid] == [c["id"]]
    assert [r.id for r in rejects] == [a["id"]] and "duplicate" in rejects[0].reason


def test_unreadable_file_degrades_to_empty(tmp_path):
    bad = tmp_path / "notions.json"
    bad.write_text("[ { oops ", encoding="utf-8")
    valid, rejects = store._load(bad, Notion)
    assert valid == [] and [r.id for r in rejects] == ["notions.json"]
    valid, rejects = store._load(tmp_path / "missing.json", Notion)
    assert valid == [] and len(rejects) == 1


@pytest.fixture
def broken_notions_file(tmp_path, monkeypatch):
    good, broken = json.loads(NOTIONS_FILE.read_text(encoding="utf-8"))[:2]
    del broken["source"]
    monkeypatch.setattr(store, "NOTIONS_FILE", _write(tmp_path / "notions.json", [good, broken]))
    store._notions_loaded.cache_clear()
    yield good["id"], broken["id"]
    store._notions_loaded.cache_clear()  # monkeypatch restores the path; drop the cached tmp content


def test_bot_keeps_running_and_reports_rejects(broken_notions_file):
    good_id, broken_id = broken_notions_file
    assert [o.id for o in load_notions()] == [good_id]
    report = store.fiches_report()["notions"]
    assert (report["chargees"], report["rejetees"]) == (1, 1)
    assert report["rejets"][0]["id"] == broken_id and "source" in report["rejets"][0]["reason"]


def test_preflight_is_strict(broken_notions_file, capsys):
    assert store._preflight() == 1
    assert "ERREUR" in capsys.readouterr().out


def test_preflight_passes_on_samples():
    assert store._preflight() == 0


# ------------------------------------------------------------------ notions through the language layer

def test_notion_found_from_arabizi():
    assert [n.id for n in search_notions("chnowa el kridi?")] == ["NOT-001"]


def test_notion_found_from_arabic_script():
    assert [n.id for n in search_notions("شنوة الكريدي؟")] == ["NOT-001"]


def test_notion_found_through_derja_bridge_only():
    # "9ardh" is not a mot-clé: it reaches NOT-001 only through the lexicon's canonical bridge to "crédit"
    assert "9ardh" not in {k for n in load_notions() for k in n.mots_cles}
    assert [n.id for n in search_notions("chnia el 9ardh")] == ["NOT-001"]


def test_unrelated_query_finds_no_notion():
    assert search_notions("bonjour") == []


def test_notion_pack():
    pack = FactsPack(intent="notion", lang="tn", script="arabizi", need=Need(),
                     notions=search_notions("chnowa el kridi?"))
    assert [n.id for n in pack.notions] == ["NOT-001"] and pack.products == [] and pack.empty is False


# ------------------------------------------------------------------ settings hardening

def test_claude_key_blanked_in_test_mode(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-not-a-real-key")
    monkeypatch.setenv("LLM_MODE", "test")
    assert Settings(_env_file=None).anthropic_api_key == ""
    monkeypatch.setenv("LLM_MODE", "prod")
    assert Settings(_env_file=None).anthropic_api_key == "sk-not-a-real-key"


# ------------------------------------------------------------------ SHOW_FICTITIOUS

def test_show_fictitious_false_hides_samples():
    assert store.search_notions("chnowa el kridi?", show_fictitious=False) == []


# ------------------------------------------------------------------ post-Phase-3 review: bare answers, thousands, signs


@pytest.mark.parametrize("text, expected", [
    ("3000", (3000.0, None)), ("3 000", (3000.0, None)), ("3.000", (3000.0, None)), ("3 mille", (3000.0, None)),
    ("3k", (3000.0, None)), ("1.5k", (1500.0, None)), ("3 alef", (3000.0, None)), ("٣٠٠٠", (3000.0, None)),
    ("٣ آلاف", (3000.0, None)), ("3000 dinar", (3000.0, None)), ("3000dt", (3000.0, None)), ("3000 DT !", (3000.0, None)),
    ("50 fel chhar", (50.0, "mois")), ("50 dinar par mois", (50.0, "mois")), ("1000 fel 3am", (1000.0, "annee")),
])
def test_bare_amount_reads_a_whole_message_amount(text, expected):
    assert bare_amount(text) == expected


@pytest.mark.parametrize("text", ["-500", "0", "0 dinar", "n7eb 3000", "3000 w 5000", "kridi", "", "3000 voiture"])
def test_bare_amount_rejects_everything_else(text):
    assert bare_amount(text) is None


@pytest.mark.parametrize("text, total", [
    ("n7eb kridi 3 alef dinar", 3000.0), ("نحب قرض ألف دينار", 1000.0), ("٣٠٠٠ دينار", 3000.0),
    ("n7eb credit -500 dinar", None), ("crédit de -500 DT", None), ("crédit de 0 DT", None),
])
def test_thousands_words_and_signs_in_full_sentences(text, total):
    assert extract_amounts(text).montant_total_dt == total


def test_a_range_dash_is_not_a_minus_sign():
    assert extract_amounts("un crédit de 500-1000 dinars").montant_total_dt is not None


def test_a_hyphen_after_a_letter_is_not_a_minus_sign():
    # faster-whisper writes the Arabic preposition bi- with a hyphen: "ب-3000 دينار" is 3000, not -3000.
    assert extract_amounts("نحب كريدي ب-3000 دينار").montant_total_dt == 3000.0


# ------------------------------------------------------------------ spoken numbers (Part A3: pre-pass in amounts.py)

@pytest.mark.parametrize("text,total,mode", [
    ("khamsa miya dinar", 500, "explicit_dinar"),
    ("alef w khamsa miya dinar", 1500, "explicit_dinar"),
    ("خمسة مية دينار", 500, "explicit_dinar"),
    ("ألف و خمسة مية دينار", 1500, "explicit_dinar"),
    ("ألف وخمسمية دينار", 1500, "explicit_dinar"),
    ("mille cinq cents dinars", 1500, "explicit_dinar"),
    ("نحب كريدي بثلاثة ألاف دينار", 3000, "explicit_dinar"),  # whisper beam 5, bi- glued to the number
    ("بمية دينار", 100, "explicit_dinar"),
    ("خمسة مئة دينار", 500, "explicit_dinar"),
    ("deux mille dinars", 2000, "explicit_dinar"),
    ("khamsa mlayen", 5000, "tunisian_millimes"),
    ("melyoun", 1000, "tunisian_millimes"),
    ("n7eb kridi b melyoun", 1000, "tunisian_millimes"),
    # Digit forms are unchanged by the pre-pass.
    ("3000 dinar", 3000, "explicit_dinar"),
    ("3 000 DT", 3000, "explicit_dinar"),
    ("3 alef dinar", 3000, "explicit_dinar"),
    ("un crédit de 3000 DT", 3000, "explicit_dinar"),
])
def test_spoken_amounts(text, total, mode):
    a = extract_amounts(text)
    assert (a.montant_total_dt, a.interpretation_mode, a.needs_confirmation) == (total, mode, False)


@pytest.mark.parametrize("text,value", [("alef w khamsa miya", 1500), ("khamsa miya", 500), ("tlatha alef", 3000),
                                        ("مية دينار", 100), ("3000", 3000), ("3 mille", 3000)])
def test_spoken_bare_answers(text, value):
    assert bare_amount(text) == (value, None)


def test_spoken_monthly_amount():
    assert extract_amounts("مية دينار في الشهر").montant_mensuel_dt == 100


def test_number_word_without_amount_is_not_an_amount():
    assert not bare_amount("behi, n7eb wa7ed") and extract_amounts("n7eb wa7ed").montant_total_dt is None


@pytest.mark.parametrize("text,alternatives", [("crédit de 2 millions", [2000, 2_000_000]),
                                               ("crédit de 50.000 DT", [50000, 50])])
def test_ambiguous_amount_needs_confirmation(text, alternatives):
    a = extract_amounts(text)
    assert a.needs_confirmation and a.confirm_slot == "montant_total_dt" and a.alternatives == alternatives
