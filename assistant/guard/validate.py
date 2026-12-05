"""Check a model reply against the facts pack before anyone sees it. Any failure -> the template answers.

Each check raises Rejected(reason) with a reason counted in metrics (bad_id, commitment_wording, wrong_script,
unknown_number). The checks are strict on what matters and deliberately NOT on what a fluent reply naturally
contains:

- numbers: a number is allowed if it appears in the fiches sent (fields, summaries, names, source), in the
  visitor's own stated amounts, is an integer <= 10 ("2 offres", "1er"), or is the current year. Anything else
  is an invented figure. Digits used as Arabizi letters (n7eb, 3ardh, 9addeh) are not numbers;
- length: a reply body longer than MAX_LENGTH_RATIO x the summaries it is based on (the summary in the reply's
  style of each fiche shown, + LENGTH_SLACK characters for the one "why it fits" / tie question sentence) is
  padding: rejected as too_long. Padding has no other signature the validator can see;
- script: Arabic-script style -> mostly Arabic letters; fr / en / arabizi -> that language as language.py
  reads it. Never loosened to make a style pass: a style that keeps failing goes back to the template
  (settings.model_styles), as a measured result.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Iterable, Optional

from assistant.knowledge.store import Need, Notion, Offre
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
_ID_RE = re.compile(r"\b(?:OFF|NOT)-\d+\b", re.I)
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


def allowed_numbers(fiches: Iterable[Offre | Notion], need: Optional[Need], extra: Iterable[float] = ()) -> set[float]:
    allowed: set[float] = set(float(n) for n in range(0, 11)) | {float(date.today().year)} | {float(x) for x in extra}
    for f in fiches:
        data = f.model_dump(mode="json")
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
_ARABIC_LETTER = re.compile(r"[ء-يٱ-ۓ]")
_ANY_LATIN = re.compile(r"[A-Za-z]")


def _strip_names(text: str, fiches: Iterable[Offre | Notion]) -> str:
    """Offer names and institutions are Latin even in an Arabic reply: they do not count for the script."""
    for f in fiches:
        for name in (getattr(f, "nom", None), getattr(f, "institution", None), getattr(f, "titre", None)):
            if name:
                text = text.replace(name, " ")
    return _ID_RE.sub(" ", text)


def length_limit(style: str, fiches: Iterable[Offre | Notion]) -> int:
    base = sum(len(getattr(f, _SUMMARY_FIELD.get(style, "resume_fr")).strip()) for f in fiches)
    return int(base * MAX_LENGTH_RATIO) + LENGTH_SLACK


def check_length(text: str, style: str, fiches: Iterable[Offre | Notion]) -> None:
    fiches = list(fiches)
    if not fiches:
        return
    limit, got = length_limit(style, fiches), len(text.strip())
    if got > limit:
        raise Rejected("too_long", f"{got} characters, limit {limit}")


def check_script(text: str, style: str, fiches: Iterable[Offre | Notion]) -> None:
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

def validate(out: ModelOutput, *, style: str, offers: list[Offre], notions: list[Notion], need: Optional[Need],
             extra_numbers: Iterable[float] = ()) -> None:
    """`offers` / `notions`: exactly what the code decided to show, i.e. what the prompt carried."""
    want_o, want_n = {o.id for o in offers}, {n.id for n in notions}
    if set(out.offer_ids) != want_o or set(out.notion_ids) != want_n:
        raise Rejected("bad_id", f"got {out.offer_ids}/{out.notion_ids}, want {sorted(want_o)}/{sorted(want_n)}")
    m = _COMMITMENT_RE.search(out.reply_text)
    if m:
        raise Rejected("commitment_wording", m.group(0))
    m = _PRESSURE_RE.search(out.reply_text)
    if m:
        raise Rejected("pressure_wording", m.group(0))
    check_length(out.reply_text, style, [*offers, *notions])
    check_script(out.reply_text, style, [*offers, *notions])
    allowed = allowed_numbers([*offers, *notions], need, extra_numbers)
    unknown = [n for n in numbers_in(out.reply_text) if n not in allowed]
    if unknown:
        raise Rejected("unknown_number", ", ".join(f"{n:g}" for n in unknown))
