"""Knowledge store: the EDUCATION fiches (notions and avantages), their loading and search, the need, the facts pack.

Products are not here any more (user, FinAll integration stage 2): product, company and agency facts come only from
the platform API (assistant/finall). offres.json and our own product filtering and ranking were deleted; the
platform's recommend_products answer is the product half of the facts pack, in its own order.

- Notion search goes through the Derja language layer, so Arabizi and Arabic-script queries match.

- Loading degrades, never dies: an invalid or duplicated fiche is skipped and reported (stderr line
  at import, fiches_report() for GET /health); valid fiches still load.

Strict pre-flight check of the JSON files (exit 1 on any reject):
    .\\.venv\\Scripts\\python.exe -m assistant.knowledge.store
"""

from __future__ import annotations

import json
import re
import sys
import unicodedata
from functools import lru_cache
from pathlib import Path
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from assistant.lang.derja import normalize_tunisian_query

KNOWLEDGE_DIR = Path(__file__).resolve().parent
NOTIONS_FILE = KNOWLEDGE_DIR / "notions.json"

MAX_PRODUCTS = 2  # recommendations shown in one reply (finall.products.SHOWN)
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
    """What the visitor has stated so far. Every field is optional; None means 'not stated'.

    type is the FAMILY (credit / epargne / assurance / paiement): it drives the notions and says whether the platform
    has products for it (insurance only). The four platform fields are what recommend_products is called with, in the
    order discovery asks for them. Amounts, age and cash describe the visitor: they never filter a product."""
    type: Optional[Categorie] = None
    categorie: Optional[str] = None  # one of the platform's 8 insurance category codes (finall.vocab.CATEGORY_CODES)
    governorate: Optional[str] = None  # exact spelling of one of the 24 (finall.vocab.GOVERNORATES)
    activity: Optional[str] = None  # free text; the platform derives the segment from it
    income_frequency: Optional[str] = None  # weekly | monthly | seasonal | irregular
    objet: Optional[str] = None  # what the visitor wants to protect when no category matches it ("pc"): quoted back
    montant_total_dt: Optional[float] = None
    montant_mensuel_dt: Optional[float] = None
    duree_mois: Optional[int] = None
    age: Optional[int] = None
    cash: Optional[bool] = None  # lives in cash: what cash is good for comes first in an avantage answer
    loan: Optional[bool] = None  # mentioned a loan, credit or repayment: only then is credit-life a recommendation


class FactsPack(BaseModel):
    """What the pipeline hands to a provider or to the template: notions (ours) or the platform's recommendation."""
    intent: Intent
    lang: str
    script: str
    need: Need
    products: list[dict] = Field(default_factory=list, max_length=MAX_PRODUCTS)  # recommend_products items, in order
    reco: dict = Field(default_factory=dict)  # the whole recommend_products data (counts, excluded reasons, client)
    # How the two passes went (finall.products): "micro" = micro-insurance shown; "regular" = no micro-insurance for
    # this need, regular insurers shown; None = the micro pass gave no answer. micro_excluded: the platform's own
    # "not a micro-insurance" excluded reason and count, with the total, for the scarcity line.
    micro: Optional[str] = None
    micro_excluded: Optional[dict] = None
    skipped: int = 0  # credit-life products set aside because no loan was mentioned
    notions: list[Notion] = Field(default_factory=list, max_length=MAX_NOTIONS)
    source: str = "live"  # live | cache: the product data is a local snapshot when "cache"
    cached_at: Optional[str] = None

    @property
    def empty(self) -> bool:
        return not self.products and not self.notions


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
def _notions_loaded() -> tuple[tuple[Notion, ...], tuple[Reject, ...]]:
    valid, rejects = _load(NOTIONS_FILE, Notion)
    return tuple(valid), tuple(rejects)


def load_notions() -> tuple[Notion, ...]:
    return _notions_loaded()[0]


def fiches_report() -> dict:
    """Counts and rejects, for the startup line and GET /health (Phase 3)."""
    report = {}
    for name, (valid, rejects) in (("notions", _notions_loaded()),):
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
        _safe_stderr(f"[fiches] notions: {r['notions']['chargees']} loaded, {r['notions']['rejetees']} REJECTED")
        for name in ("notions",):
            for rej in r[name]["rejets"]:
                _safe_stderr(f"[fiches] REJECTED {name} {rej['id']}: {rej['reason']}")
    except Exception as exc:  # reporting must never be what kills the bot
        try:
            _safe_stderr(f"[fiches] report failed: {type(exc).__name__}")
        except Exception:
            pass


def _fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", text.casefold()) if not unicodedata.combining(c)).strip()


def _show_fictitious(flag: Optional[bool]) -> bool:
    if flag is not None:
        return flag
    from assistant.settings import settings  # read at call time so a flipped .env applies on restart
    return settings.show_fictitious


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


def _preflight() -> int:
    """Strict check for whoever edits the JSON files: any reject -> list them all, exit 1."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # cp1252 console + Arabic text must not crash the check
    r = fiches_report()
    bad = [(name, rej) for name in ("notions",) for rej in r[name]["rejets"]]
    for name, rej in bad:
        print(f"ERREUR {name} {rej['id']}: {rej['reason']}")
    if bad:
        print(f"ÉCHEC: {len(bad)} fiche(s) rejetée(s). Elles ne seront jamais recommandées tant qu'elles ne sont pas corrigées.")
        return 1
    n = load_notions()
    print(f"OK: {len(n)} notions ({sum(x.fictif for x in n)} fictives)")
    return 0


if __name__ == "__main__":
    sys.exit(_preflight())
else:
    _startup_line()
