"""Knowledge store: fiche models, loading, offer filtering/ranking, notion search, the facts pack.

Rules (pinned with the user before Phase 3):
- Filtering: a need field that is not stated never excludes an offer, and neither does a fiche field
  that is not filled. Monthly amounts are compared only with monthly fields, totals only with totals.
- Ranking is neutral between institutions: number of satisfied stated criteria, then the narrowest
  total-amount band, then fiche id. Never file order, institution, or a hardcoded priority.
- Notion search goes through the Derja language layer, so Arabizi and Arabic-script queries match.

- Loading degrades, never dies: an invalid or duplicated fiche is skipped and reported (stderr line
  at import, fiches_report() for GET /health); valid fiches still load.

Strict pre-flight check of the JSON files (exit 1 on any reject):
    .\\.venv\\Scripts\\python.exe -m assistant.knowledge.store
"""

from __future__ import annotations

import json
import math
import re
import sys
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from assistant.lang.derja import normalize_tunisian_query

KNOWLEDGE_DIR = Path(__file__).resolve().parent
OFFRES_FILE = KNOWLEDGE_DIR / "offres.json"
NOTIONS_FILE = KNOWLEDGE_DIR / "notions.json"

MAX_OFFERS = 8
MAX_NOTIONS = 2

Categorie = Literal["paiement", "epargne", "credit", "assurance"]
Intent = Literal["notion", "besoin", "hors_sujet", "avantage"]


# --------------------------------------------------------------------------- models

class _Strict(BaseModel):
    # extra="forbid": a misspelled key in a hand-written fiche fails at load instead of vanishing.
    model_config = ConfigDict(extra="forbid")


class Source(_Strict):
    titre: str = Field(min_length=1)
    date: str = Field(min_length=1)  # "2026-11"
    url: Optional[str] = None


class Conditions(_Strict):
    age_min: Optional[int] = None
    age_max: Optional[int] = None
    regions: list[str] = []  # empty = every region


class _Fiche(_Strict):
    fictif: bool = False
    source: Source  # mandatory: a fiche with nothing to cite cannot be shown
    resume_derja_ar: str = Field(min_length=1)
    resume_arabizi: str = Field(min_length=1)
    resume_fr: str = Field(min_length=1)


class Texte(_Strict):
    """A short text in the three scripts the fiches are written in (English readers get fr, as for the summaries)."""
    fr: str = Field(min_length=1)
    derja_ar: str = Field(min_length=1)
    arabizi: str = Field(min_length=1)


class Offre(_Fiche):
    id: str = Field(pattern=r"^OFF-\d{3,}$")
    institution: str = Field(min_length=1)
    nom: str = Field(min_length=1)
    categorie: Categorie
    type: str = Field(min_length=1)  # finer label, e.g. "micro_assurance_sante"
    public_cible: list[str] = []  # empty = everyone
    conditions: Conditions = Conditions()
    montant_min_dt: Optional[float] = None  # total amount band (credit, savings goal...)
    montant_max_dt: Optional[float] = None
    prime_dt_mois: Optional[float] = None  # monthly premium (insurance)
    mensualite_min_dt: Optional[float] = None  # smallest monthly payment (credit instalment, savings deposit)
    duree_min_mois: Optional[int] = None  # duration band in months (credit term, savings lock-in...);
    duree_max_mois: Optional[int] = None  # schema frozen now, filtering on it NOT implemented yet
    garanties: list[str] = []
    exclusions: list[str] = []
    pieces: list[str] = []
    # Can it be paid in cash (at an agent, an office)? null = not stated: never excludes, never shown.
    paiement_cash: Optional[bool] = None

    @model_validator(mode="after")
    def _bands_are_ordered(self) -> "Offre":
        for lo, hi in (("montant_min_dt", "montant_max_dt"), ("duree_min_mois", "duree_max_mois")):
            a, b = getattr(self, lo), getattr(self, hi)
            if a is not None and b is not None and a > b:
                raise ValueError(f"{lo} > {hi}")
        return self

    @property
    def cout_mensuel_dt(self) -> Optional[float]:
        return self.prime_dt_mois if self.prime_dt_mois is not None else self.mensualite_min_dt


class Notion(_Fiche):
    """type "notion" answers "what is X"; type "avantage" answers "what do I gain", "why should I", "cash or wallet".

    An avantage fiche MUST name its cost: gain and cout are both required, so a one-sided fiche can neither be
    written nor displayed (it is rejected at load like any invalid fiche). pour_qui says who it is worth it for.
    etape (optional, both types) is the concrete next step: which papers, where to go."""
    id: str = Field(pattern=r"^(NOT|AVA)-\d{3,}$")
    type: Literal["notion", "avantage"] = "notion"
    titre: str = Field(min_length=1)
    mots_cles: list[str] = Field(min_length=1)
    gain: Optional[Texte] = None  # what the person gains in their life, not in finance language
    cout: Optional[Texte] = None  # the cost, the condition, or what they give up
    pour_qui: Optional[Texte] = None
    etape: Optional[Texte] = None

    @model_validator(mode="after")
    def _avantage_names_its_cost(self) -> "Notion":
        if self.type == "avantage":
            if self.gain is None or self.cout is None:
                raise ValueError("an avantage fiche needs both gain and cout (a benefit with no cost is not shown)")
            if not self.id.startswith("AVA-"):
                raise ValueError("an avantage fiche id starts with AVA-")
        else:
            if self.gain is not None or self.cout is not None or self.pour_qui is not None:
                raise ValueError("gain / cout / pour_qui belong to an avantage fiche (type \"avantage\")")
            if not self.id.startswith("NOT-"):
                raise ValueError("a notion fiche id starts with NOT-")
        return self


class Need(BaseModel):
    """What the visitor has stated so far. Every field is optional; None means 'not stated'."""
    type: Optional[Categorie] = None  # compared with Offre.categorie
    montant_total_dt: Optional[float] = None
    montant_mensuel_dt: Optional[float] = None
    duree_mois: Optional[int] = None  # carried for discovery/the model; no fiche field filters on it yet
    profil: Optional[str] = None  # compared with Offre.public_cible
    region: Optional[str] = None
    age: Optional[int] = None
    sous_type: Optional[str] = None  # what to protect/finance ("sante", "agricole"...): substring of Offre.type
    cash: Optional[bool] = None  # wants to pay in cash: excludes only offers that say paiement_cash = false


class FactsPack(BaseModel):
    """What Phase 3's pipeline hands to a provider or to the template."""
    intent: Intent
    lang: str
    script: str
    need: Need
    offers: list[Offre] = Field(default_factory=list, max_length=MAX_OFFERS)
    notions: list[Notion] = Field(default_factory=list, max_length=MAX_NOTIONS)
    ex_aequo: int = 0  # how many offers share the top rank (same score and band): >= 3 means "do not pick one"

    @property
    def empty(self) -> bool:
        return not self.offers and not self.notions


# --------------------------------------------------------------------------- loading

# Degrade, never die: one bad fiche costs that fiche, not the demo. Invalid fiches are skipped
# (never recommended) and reported; only the pre-flight check (`python -m ...store`) is strict.

class Reject(BaseModel):
    id: str  # fiche id, "#<position>" if it has none, or the file name for a file-level failure
    reason: str


def _reason(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        return "; ".join(f"{'.'.join(str(p) for p in e['loc']) or '(fiche)'}: {e['msg']}" for e in exc.errors())
    return f"{type(exc).__name__}: {exc}"


def _load(path: Path, model: type[_Fiche]) -> tuple[list, list[Reject]]:
    """Return (valid fiches, rejects). Never raises for content problems."""
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # missing file, invalid JSON
        return [], [Reject(id=path.name, reason=_reason(exc))]
    if not isinstance(raw, list):
        return [], [Reject(id=path.name, reason="top level must be a JSON list of fiches")]
    valid, rejects = [], []
    for pos, entry in enumerate(raw):
        label = str(entry.get("id") or f"#{pos}") if isinstance(entry, dict) else f"#{pos}"
        try:
            valid.append(model.model_validate(entry))
        except Exception as exc:
            rejects.append(Reject(id=label, reason=_reason(exc)))
    # A duplicated id is ambiguous (the UI draws cards from ids): reject every copy, keep none.
    counts: dict[str, int] = {}
    for it in valid:
        counts[it.id] = counts.get(it.id, 0) + 1
    dupes = {i for i, c in counts.items() if c > 1}
    for i in sorted(dupes):
        rejects.append(Reject(id=i, reason=f"duplicate id ({counts[i]} fiches) — all copies rejected"))
    return [it for it in valid if it.id not in dupes], rejects


@lru_cache(maxsize=1)
def _offres_loaded() -> tuple[tuple[Offre, ...], tuple[Reject, ...]]:
    valid, rejects = _load(OFFRES_FILE, Offre)
    return tuple(valid), tuple(rejects)


@lru_cache(maxsize=1)
def _notions_loaded() -> tuple[tuple[Notion, ...], tuple[Reject, ...]]:
    valid, rejects = _load(NOTIONS_FILE, Notion)
    return tuple(valid), tuple(rejects)


def load_offres() -> tuple[Offre, ...]:
    return _offres_loaded()[0]


def load_notions() -> tuple[Notion, ...]:
    return _notions_loaded()[0]


def fiches_report() -> dict:
    """Counts and rejects, for the startup line and GET /health (Phase 3)."""
    report = {}
    for name, (valid, rejects) in (("offres", _offres_loaded()), ("notions", _notions_loaded())):
        report[name] = {
            "chargees": len(valid),
            "rejetees": len(rejects),
            "rejets": [r.model_dump() for r in rejects],
        }
    return report


def _safe_stderr(line: str) -> None:
    # A Windows console may be cp1252: an Arabic id must not raise UnicodeEncodeError at import.
    enc = getattr(sys.stderr, "encoding", None) or "utf-8"
    sys.stderr.write(line.encode(enc, errors="replace").decode(enc) + "\n")


def _startup_line() -> None:
    """One summary line at import (uvicorn startup), plus one line per rejected fiche. Never raises."""
    try:
        r = fiches_report()
        _safe_stderr(f"[fiches] offres: {r['offres']['chargees']} loaded, {r['offres']['rejetees']} REJECTED | "
                     f"notions: {r['notions']['chargees']} loaded, {r['notions']['rejetees']} REJECTED")
        for name in ("offres", "notions"):
            for rej in r[name]["rejets"]:
                _safe_stderr(f"[fiches] REJECTED {name} {rej['id']}: {rej['reason']}")
    except Exception as exc:  # reporting must never be what kills the bot
        try:
            _safe_stderr(f"[fiches] report failed: {type(exc).__name__}")
        except Exception:
            pass


# --------------------------------------------------------------------------- offers

def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c)).strip()


def _score(offre: Offre, need: Need) -> Optional[int]:
    """Number of stated criteria the offer positively satisfies, or None if one excludes it."""
    score = 0
    if need.type is not None:
        if offre.categorie != need.type:
            return None
        score += 1
    if need.montant_total_dt is not None and (offre.montant_min_dt is not None or offre.montant_max_dt is not None):
        lo = offre.montant_min_dt if offre.montant_min_dt is not None else -math.inf
        hi = offre.montant_max_dt if offre.montant_max_dt is not None else math.inf
        if not lo <= need.montant_total_dt <= hi:
            return None
        score += 1
    if need.montant_mensuel_dt is not None and offre.cout_mensuel_dt is not None:
        if offre.cout_mensuel_dt > need.montant_mensuel_dt:
            return None
        score += 1
    if need.profil and offre.public_cible:
        if _fold(need.profil) not in {_fold(p) for p in offre.public_cible}:
            return None
        score += 1
    c = offre.conditions
    if need.age is not None and (c.age_min is not None or c.age_max is not None):
        if (c.age_min is not None and need.age < c.age_min) or (c.age_max is not None and need.age > c.age_max):
            return None
        score += 1
    if need.region and c.regions:
        if _fold(need.region) not in {_fold(r) for r in c.regions}:
            return None
        score += 1
    if need.sous_type:
        if _fold(need.sous_type) not in _fold(offre.type):
            return None
        score += 1
    if need.cash and offre.paiement_cash is not None:
        if not offre.paiement_cash:
            return None
        score += 1
    return score


# The criteria a visitor can state, in the order an honest "nothing covers that" names them.
CRITERIA = ("sous_type", "profil", "region", "age", "montant_total_dt", "montant_mensuel_dt", "cash")


def blocking_criteria(need: Need, show_fictitious: Optional[bool] = None) -> tuple[list[str], list[Offre]]:
    """When no offer matches: which single stated criterion, once dropped, lets offers through, and those offers.
    -> ([criteria that each alone block], offers matching without the first of them). ([], []) when even the
    product family has nothing, or when no single criterion explains it."""
    blocking, alternatives = [], []
    for k in CRITERIA:
        if getattr(need, k) in (None, False):
            continue
        relaxed = filter_offres(need.model_copy(update={k: None}), show_fictitious=show_fictitious)
        if relaxed:
            blocking.append(k)
            alternatives = alternatives or relaxed
    return blocking, alternatives


def _band_width(offre: Offre, need: Need) -> float:
    """Only meaningful when a total is stated; otherwise every offer ties, so a band never buys rank."""
    if need.montant_total_dt is None:
        return 0.0
    if offre.montant_min_dt is not None and offre.montant_max_dt is not None:
        return offre.montant_max_dt - offre.montant_min_dt
    return math.inf


def _show_fictitious(flag: Optional[bool]) -> bool:
    if flag is not None:
        return flag
    from assistant.settings import settings  # read at call time so a flipped .env applies on restart
    return settings.show_fictitious


def _rank(need: Need, offres, show_fictitious: Optional[bool]) -> list[tuple[tuple, Offre]]:
    pool = load_offres() if offres is None else offres
    show = _show_fictitious(show_fictitious)
    ranked = [((-s, _band_width(o, need)), o) for o in pool
              if (show or not o.fictif) and (s := _score(o, need)) is not None]
    ranked.sort(key=lambda ko: (ko[0], ko[1].id))
    return ranked


def filter_offres(need: Need, offres: Optional[list[Offre] | tuple[Offre, ...]] = None,
                  show_fictitious: Optional[bool] = None) -> list[Offre]:
    """Matching offers, ranked neutrally, at most MAX_OFFERS. show_fictitious=None reads settings."""
    return [o for _, o in _rank(need, offres, show_fictitious)[:MAX_OFFERS]]


def count_ex_aequo(need: Need, offres: Optional[list[Offre] | tuple[Offre, ...]] = None,
                   show_fictitious: Optional[bool] = None) -> int:
    """How many matching offers share the top rank key (score, band): only the id would separate them."""
    ranked = _rank(need, offres, show_fictitious)
    return sum(1 for key, _ in ranked if key == ranked[0][0]) if ranked else 0


# --------------------------------------------------------------------------- notions

_TOKEN_RE = re.compile(r"\w+", re.UNICODE)  # \w covers Arabic letters; a wider range would swallow ؟ and ،


def _tokens(text: str) -> set[str]:
    out = set()
    for tok in _TOKEN_RE.findall(_fold(text)):
        if tok.startswith("ال") and len(tok) > 3:  # Arabic article: الكريدي -> كريدي
            tok = tok[2:]
        out.add(tok)
    return out


def query_tokens(text: str) -> set[str]:
    """All tokens of `text` after the Derja layer (normalised + canonical bridge, accents folded, ال stripped), plus
    the singular of a plural token when that singular is a catalogue keyword ("credits" -> "credit")."""
    if not (text and text.strip()):
        return set()
    toks = set().union(*_forms(text))
    vocab = _vocabulary()
    return toks | {s for t in toks for s in _singulars(t) if s in vocab}


# Words that pass through `_` or `-` are split before matching: "micro_assurances", "micro-credits".
_SEPARATORS_RE = re.compile(r"[_\-]+")
_LATIN_TOKEN_RE = re.compile(r"[a-z0-9]+")
_REGISTERED_VOCAB: set[str] = set()


def register_vocabulary(words) -> None:
    """discovery.py registers its product / sub-type / profile words, so their plurals resolve too."""
    _REGISTERED_VOCAB.update(words)


def _vocabulary() -> set[str]:
    """Every keyword token a plural may fall back to: the lexicons registered by discovery and the fiches' mots_cles."""
    vocab = set(_REGISTERED_VOCAB)
    for n in _notions_loaded()[0]:
        for kw in n.mots_cles:
            for form in _keyword_forms(kw):
                vocab |= form
    return vocab


def _singulars(tok: str) -> list[str]:
    """Plural endings: Latin "-s" on 5+ characters ("credits", "assurances"), Arabizi "-at" ("ta2minat") and Arabic
    "ات" ("تأمينات"). Only kept by query_tokens when the singular is a known keyword."""
    out = []
    if _LATIN_TOKEN_RE.fullmatch(tok):
        if len(tok) >= 5 and tok.endswith("s"):
            out.append(tok[:-1])
        if len(tok) >= 6 and tok.endswith("at"):
            out.append(tok[:-2])
    elif len(tok) >= 5 and tok.endswith("ات"):
        out.append(tok[:-2])
    return out


def _forms(text: str) -> list[set[str]]:
    """Token sets of the Derja-normalised text and of its canonical FR/AR bridge."""
    norm = normalize_tunisian_query(_SEPARATORS_RE.sub(" ", text))
    forms = [_tokens(norm["normalized_text"]), _tokens(norm["canonical_fr_ar"])]
    return [f for f in forms if f]


@lru_cache(maxsize=256)
def _keyword_forms(keyword: str) -> tuple[frozenset[str], ...]:
    return tuple(frozenset(f) for f in _forms(keyword))


# A catalogue keyword glued inside a longer token still counts: speech-to-text fuses words ("نحب كريدي" -> "نفكريدي").
# Fusion attaches clitics and verbal prefixes in FRONT of the word, in both scripts, so the keyword always lands at
# the END of the token. Rule: the token ends with the keyword, and what precedes it is 1 to 3 characters, every one
# a plausible clitic / verbal prefix. Guards: the keyword has at least SUBSTRING_MIN_KEYWORD characters, and an
# exact match always wins (the substring pass runs only when no exact match exists).
SUBSTRING_MIN_KEYWORD = 5
SUBSTRING_MAX_PREFIX = 3
PREFIX_CHARS_AR = frozenset("بوفلانتيسم")
PREFIX_CHARS_LATIN = frozenset("ntywblfm")


def substring_hit(keyword: str, tokens: set[str] | frozenset[str]) -> bool:
    if len(keyword) < SUBSTRING_MIN_KEYWORD:
        return False
    for t in tokens:
        prefix = t[:-len(keyword)]
        if t.endswith(keyword) and 0 < len(prefix) <= SUBSTRING_MAX_PREFIX and (
                set(prefix) <= PREFIX_CHARS_AR or set(prefix) <= PREFIX_CHARS_LATIN):
            return True
    return False


def search_notions(query: str, notions: Optional[list[Notion] | tuple[Notion, ...]] = None,
                   show_fictitious: Optional[bool] = None, kind: str = "notion") -> list[Notion]:
    """Fiches of type `kind` (notion | avantage) whose keywords appear in the query, both normalised through the
    language layer."""
    return [n for n, _ in notion_matches(query, notions, show_fictitious, kind)]


def notion_matches(query: str, notions: Optional[list[Notion] | tuple[Notion, ...]] = None,
                   show_fictitious: Optional[bool] = None, kind: str = "notion") -> list[tuple[Notion, list[str]]]:
    """search_notions with, per fiche, the keywords that actually matched (exact / normalised, else the fused-token
    rule): discovery's relevance floor reads them."""
    pool = load_notions() if notions is None else notions
    show = _show_fictitious(show_fictitious)
    q = query_tokens(query)
    if not q:
        return []
    hits = []
    pool = [n for n in pool if not (n.fictif and not show) and n.type == kind]
    for n in pool:
        matched = [kw for kw in n.mots_cles if any(form <= q for form in _keyword_forms(kw))]
        if matched:
            hits.append((matched, n))
    if not hits:  # exact matches win; only then a keyword glued inside a longer token
        for n in pool:
            matched = [kw for kw in n.mots_cles for form in _keyword_forms(kw)
                       if len(form) == 1 and substring_hit(next(iter(form)), q)]
            if matched:
                hits.append((matched, n))
    hits.sort(key=lambda mn: (-len(mn[0]), mn[1].id))
    return [(n, m) for m, n in hits[:MAX_NOTIONS]]


# --------------------------------------------------------------------------- facts pack

def build_facts(
    intent: Intent,
    need: Need,
    *,
    lang: str,
    script: str,
    query: str = "",
    offres: Optional[list[Offre] | tuple[Offre, ...]] = None,
    notions: Optional[list[Notion] | tuple[Notion, ...]] = None,
    show_fictitious: Optional[bool] = None,
) -> FactsPack:
    found_offres: list[Offre] = []
    found_notions: list[Notion] = []
    ex_aequo = 0
    if intent == "besoin":
        found_offres = filter_offres(need, offres, show_fictitious)
        ex_aequo = count_ex_aequo(need, offres, show_fictitious)
    elif intent == "notion":
        found_notions = search_notions(query, notions, show_fictitious)
    return FactsPack(intent=intent, lang=lang, script=script, need=need,
                     offers=found_offres, notions=found_notions, ex_aequo=ex_aequo)


def _preflight() -> int:
    """Strict check for whoever edits the JSON files: any reject -> list them all, exit 1."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # cp1252 console + Arabic text must not crash the check
    r = fiches_report()
    bad = [(name, rej) for name in ("offres", "notions") for rej in r[name]["rejets"]]
    for name, rej in bad:
        print(f"ERREUR {name} {rej['id']}: {rej['reason']}")
    if bad:
        print(f"ÉCHEC: {len(bad)} fiche(s) rejetée(s). Elles ne seront jamais recommandées tant qu'elles ne sont pas corrigées.")
        return 1
    o, n = load_offres(), load_notions()
    print(f"OK: {len(o)} offres, {len(n)} notions "
          f"({sum(x.fictif for x in o)} offres fictives, {sum(x.fictif for x in n)} notions fictives)")
    return 0


if __name__ == "__main__":
    sys.exit(_preflight())
else:
    _startup_line()
