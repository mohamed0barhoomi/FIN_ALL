"""Check a model reply against the facts pack before anyone sees it. Any failure -> the template answers.

Each check raises Rejected(reason) with a reason counted in metrics (bad_id, commitment_wording, price_claim,
wrong_script, unknown_number). The checks are strict on what matters and deliberately NOT on what a fluent reply naturally
contains:

Fiches are our notions (pydantic models) and the platform's products (dicts, exactly as recommend_products returned
them). Product, company and agency ids (pr-..., co-..., imf-..., ag-...) are never read as numbers.

- numbers: a number is allowed if it appears in the fiches sent (fields, summaries, names, source), in the
  visitor's own stated amounts, is an integer <= 10 ("2 offres", "1er"), or is the current year. Anything else
  is an invented figure. Digits used as Arabizi letters (n7eb, 3ardh, 9addeh) are not numbers;
- length: a reply body longer than MAX_LENGTH_RATIO x the text it is based on (a notion's summary in the reply's
  style; a product's reasons + to_verify) + LENGTH_SLACK characters is padding: rejected as too_long. Padding has
  no other signature the validator can see;
- commitment: "garanti(e)" is a promise and is rejected; the NOUN "les garanties" (an insurance's coverage, in the
  platform's own reasons: "Garanties détaillées publiées") is not;
- price claim (stage 3): no insurer publishes a price, so a reply may not say or suggest one: "pas cher",
  "abordable", "gratuit", "ça coûte", "cheap", "affordable", "rkhis", "رخيص"... are rejected as price_claim
  unless the same word is in the facts sent (an avantage fiche's own cost line). "Tarif non publié : demandez un
  devis" and "pas de prix publié" are the platform's message, never a claim. Amounts the insurance PAYS (a daily
  hospital allowance) stay allowed: they are in the product's data and pass the number check;
- script: Arabic-script style -> mostly Arabic letters; fr / en / arabizi -> that language as language.py
  reads it. Never loosened to make a style pass: a style that keeps failing goes back to the template
  (settings.model_styles), as a measured result.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Iterable, Optional

from pydantic import BaseModel

from assistant.knowledge.store import Need, Notion
from assistant.lang.language import detect_language_and_script
from assistant.providers.base import ModelOutput


MAX_LENGTH_RATIO = 2.0
LENGTH_SLACK = 40
_SUMMARY_FIELD = {"fr": "resume_fr", "en": "resume_fr", "ar": "resume_derja_ar", "arabizi": "resume_arabizi"}


class Rejected(Exception):
    def __init__(self, reason: str, detail: str = "") -> None:
        super().__init__(f"{reason}: {detail}" if detail else reason)
        self.reason = reason
        self.detail = detail


# ------------------------------------------------------------------ numbers

_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_ID_RE = re.compile(r"\b(?:OFF|NOT|AVA)-\d+\b|\b(?:pr|co|imf|ag|mut)-[\w-]+", re.I)
# "3 000" / "3.000" / "3,000" (thousands groups of exactly 3 digits) or a plain number "12", "3,5", "1.5".
_NUMBER_RE = re.compile(r"\d{1,3}(?:[   .,]\d{3})+(?!\d)|\d+(?:[.,]\d+)?")
_LATIN_LETTER = re.compile(r"[A-Za-zÀ-ÿ]")
_ATTACHED_WORD = re.compile(r"[A-Za-zÀ-ÿ]+")
# What may stick to a number without making it an Arabizi letter: units and ordinals ("12DT", "1er", "3k").
_NUMBER_SUFFIXES = {"dt", "tnd", "d", "k", "er", "ere", "re", "e", "eme", "ème", "è", "st", "nd", "rd", "th", "x"}


def _value(token: str) -> float:
    if re.fullmatch(r"\d{1,3}(?:[   .,]\d{3})+", token):
        return float(re.sub(r"\D", "", token))
    return float(token.replace(",", "."))


def numbers_in(text: str) -> list[float]:
    """Every number written in `text`, skipping fiche ids and Arabizi letter-digits."""
    text = _ID_RE.sub(" ", (text or "").translate(_DIGITS))
    out = []
    for m in _NUMBER_RE.finditer(text):
        before = text[m.start() - 1] if m.start() else ""
        if before and _LATIN_LETTER.match(before):
            continue  # n7eb, a9sat: a letter, not a number
        attached = _ATTACHED_WORD.match(text, m.end())
        if attached and attached.group(0).lower() not in _NUMBER_SUFFIXES:
            continue  # 3ardh, 9addeh, 7achti
        out.append(_value(m.group(0)))
    return out


Fiche = Notion | dict  # a notion, or one product as the platform returned it


def _data(f: Fiche) -> dict:
    return f.model_dump(mode="json") if isinstance(f, BaseModel) else dict(f)


def _names(f: Fiche) -> list[str]:
    if isinstance(f, BaseModel):
        return [x for x in (getattr(f, "titre", None),) if x]
    return [str(f[k]) for k in ("name", "company_name", "category_label") if f.get(k)]


def _base_text(f: Fiche, style: str) -> str:
    if isinstance(f, BaseModel):
        return getattr(f, _SUMMARY_FIELD.get(style, "resume_fr")).strip()
    return " ".join(str(x) for x in [*(f.get("reasons") or []), *(f.get("to_verify") or [])])


def allowed_numbers(fiches: Iterable[Fiche], need: Optional[Need], extra: Iterable[float] = ()) -> set[float]:
    allowed: set[float] = set(float(n) for n in range(0, 11)) | {float(date.today().year)} | {float(x) for x in extra}
    for f in fiches:
        data = _data(f)
        for v in _walk(data):
            if isinstance(v, bool):
                continue
            if isinstance(v, (int, float)):
                allowed.add(float(v))
            elif isinstance(v, str):
                allowed.update(numbers_in(v))
    if need is not None:
        for v in (need.montant_total_dt, need.montant_mensuel_dt, need.duree_mois, need.age):
            if v is not None:
                allowed.add(float(v))
    return allowed


def _walk(v):
    if isinstance(v, dict):
        for x in v.values():
            yield from _walk(x)
    elif isinstance(v, list):
        for x in v:
            yield from _walk(x)
    else:
        yield v


# ------------------------------------------------------------------ wording and script

_COMMITMENT_RE = re.compile(
    r"\bgaranti(?:e|es|s)?\b|\bguarantee[sd]?\b|\baccept[ée]e?s?\b|\baccepted\b|\bapprouv[ée]e?s?\b|\bapproved\b"
    r"|\bmadhmoun\w*|\bmadmoun\w*|مضمون\w*|مقبول\w*|موافق عليه",
    re.I,
)
# Part B3: no pressure. The visitor decides; no "you should", no "don't miss out", no urgency.
_PRESSURE_RE = re.compile(
    r"\bvous devriez\b|\btu devrais\b|\bil faut absolument\b|\bne (?:ratez|manquez) pas\b|\bd[ée]p[êe]chez[- ]vous\b|\bvite\b|\bimm[ée]diatement\b|\bsans attendre\b|\bderni[èe]re chance\b"
    r"|\byou should\b|\byou must\b|\bdon'?t miss\b|\bhurry\b|\bact now\b|\blast chance\b|\bright away\b"
    r"|\blazem t\w*\b|\bas3a\b|\bfissa3\b|\bbel ghosba\b|لازمك|لازم تـ?\w*|فيسع|بالغصبة|أسرع",
    re.I,
)
# The noun "les garanties" (what an insurance covers) is not the promise "garanti": removed before the check.
_COVERAGE_NOUN_RE = re.compile(
    r"\b(?:les|des|vos|ses|aux|mes|leurs|nos|ces)\s+garanties\b|\bgaranties\s+(?:d[ée]taill|publi|couvert|propos)\w*",
    re.I)
# Stage 3: what would state or suggest a price. Matched words are rejected unless the facts sent contain them.
_PRICE_CLAIM_RE = re.compile(
    r"\b(?:pas|peu|moins) ch[eè]r\w*|\bbon march[ée]\b|\babordable\w*|\bgratuit\w*|\bsans frais\b"
    r"|\bpetit prix\b|\bprix (?:bas|r[ée]duit|int[ée]ressant)\w*|\bco[ûu]te(?:nt|ra)?\b|\bco[ûu]t de\b|\bprime de\b"
    r"|\bcheap\w*|\baffordabl\w*|\binexpensive\b|\bfree of charge\b|\blow[- ]cost\b|\bit costs\b|\bpremium of\b"
    r"|\br(?:k|5)his\w*|\bm(?:ou|e)ch gh(?:a|e)li\w*|\bbla flous\b|\bbel ba(?:la|le)ch\b"
    r"|رخيص\w*|ببلاش|مجان\w*|(?:مش|موش) غالي\w*",
    re.I,
)
# The platform's own "no price" message and a quote request are never a claim.
_NO_PRICE_RE = re.compile(
    r"\b(?:tarif|prix|price|premium)s?\s+(?:non|not|pas)\s+publi\w*|\bpas de (?:tarif|prix)\s+publi\w*"
    r"|\bno (?:price|premium) (?:is )?published\b|\bdevis\b|\bquote\b|تسعيرة|\bta?s3ira\b",
    re.I)
_ARABIC_LETTER = re.compile(r"[ء-يٱ-ۓ]")
_ANY_LATIN = re.compile(r"[A-Za-z]")


def check_price_claim(text: str, fiches: Iterable[Fiche]) -> None:
    """Stage 3: a reply never states or suggests a price the platform does not publish."""
    facts = " ".join(str(v) for f in fiches for v in _walk(_data(f)) if isinstance(v, str)).lower()
    for m in _PRICE_CLAIM_RE.finditer(_NO_PRICE_RE.sub(" ", text)):
        if m.group(0).lower() not in facts:
            raise Rejected("price_claim", m.group(0))


def _strip_names(text: str, fiches: Iterable[Fiche]) -> str:
    """Product, company and notion names are Latin even in an Arabic reply: they do not count for the script."""
    for f in fiches:
        for name in _names(f):
            text = text.replace(name, " ")
    return _ID_RE.sub(" ", text)


def length_limit(style: str, fiches: Iterable[Fiche]) -> int:
    base = sum(len(_base_text(f, style)) for f in fiches)
    return int(base * MAX_LENGTH_RATIO) + LENGTH_SLACK


def check_length(text: str, style: str, fiches: Iterable[Fiche]) -> None:
    fiches = list(fiches)
    if not fiches:
        return
    limit, got = length_limit(style, fiches), len(text.strip())
    if got > limit:
        raise Rejected("too_long", f"{got} characters, limit {limit}")


def check_script(text: str, style: str, fiches: Iterable[Fiche]) -> None:
    body = _strip_names(text, fiches)
    ar = len(_ARABIC_LETTER.findall(body))
    lat = len(_ANY_LATIN.findall(body))
    if style == "ar":
        if ar == 0 or ar / (ar + lat) < 0.7:
            raise Rejected("wrong_script", f"style ar, arabic letters {ar}, latin {lat}")
        return
    if ar > 0.05 * max(1, ar + lat):
        raise Rejected("wrong_script", f"style {style}, arabic letters {ar}, latin {lat}")
    want = {"fr": "fr", "en": "en", "arabizi": "tn"}[style]
    got = detect_language_and_script(body).get("lang")
    if got != want:
        raise Rejected("wrong_script", f"style {style}, detected {got}")


# ------------------------------------------------------------------ the validator

def validate(out: ModelOutput, *, style: str, products: list[dict], notions: list[Notion], need: Optional[Need],
             extra_numbers: Iterable[float] = ()) -> None:
    """`products` / `notions`: exactly what the code decided to show, i.e. what the prompt carried."""
    want_o, want_n = [str(p.get("product_id")) for p in products], {n.id for n in notions}
    if set(out.offer_ids) != set(want_o) or set(out.notion_ids) != want_n:  # the frame keeps the platform's order
        raise Rejected("bad_id", f"got {out.offer_ids}/{out.notion_ids}, want {want_o}/{sorted(want_n)}")
    m = _COMMITMENT_RE.search(_COVERAGE_NOUN_RE.sub(" ", out.reply_text))
    if m:
        raise Rejected("commitment_wording", m.group(0))
    m = _PRESSURE_RE.search(out.reply_text)
    if m:
        raise Rejected("pressure_wording", m.group(0))
    fiches = [*products, *notions]
    check_price_claim(out.reply_text, fiches)
    check_length(out.reply_text, style, fiches)
    check_script(out.reply_text, style, fiches)
    allowed = allowed_numbers(fiches, need, extra_numbers)
    unknown = [n for n in numbers_in(out.reply_text) if n not in allowed]
    if unknown:
        raise Rejected("unknown_number", ", ".join(f"{n:g}" for n in unknown))
