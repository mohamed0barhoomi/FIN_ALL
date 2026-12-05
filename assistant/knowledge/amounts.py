"""Finance adapter over assistant.lang.quantities.parse_quantities (which is NOT edited).

The parser was written for industrial land: it reads "12 dinars par mois" as a price per square
metre and "300 dinar fel chhar" as a total budget. Here every amount is re-read in context:

- a MONTHLY marker attached to it or right next to it makes it montant_mensuel_dt, whatever kind
  the parser gave it;
- ANOTHER periodicity (week, quarter, year, every N months) fills NEITHER amount field and sets
  periodicite_autre, so discovery can ask "c'est par mois ?". It is never converted to monthly:
  that would invent precision the visitor did not give;
- with no periodicity, a total_budget stays montant_total_dt;
- square metres never leave this module.
"""

from __future__ import annotations

import re
from typing import Optional

from pydantic import BaseModel

from assistant.lang.quantities import parse_quantities

_MONEY_KINDS = {"total_budget", "unit_price_m2"}

# A connector is required before a bare unit word ("par an", "fel 3am", "كل شهر"); adjectives
# ("mensuel", "chahria", "annuelle", "سنوي") stand alone.
_CONNECT = (r"(?:/\s*|par\s+|per\s+|a\s+|every\s+|each\s+|chaque\s+|tous\s+les\s+|toutes\s+les\s+"
            r"|(?:kol|koll|fel|fil|fi|f)\s+(?:el\s+|l\s*)?|في\s+|كل\s+|بال|لل)")

_UNITS = {
    "mois": r"(?:mois|month|chhar|chahr|chhor|shhar|الشهر|شهر)",
    "semaine": r"(?:semaine|week|jem3a|jom3a|joma3a|jem3a|sbou3|sbo3|osbou3|الجمعة|جمعة|الأسبوع|أسبوع|الاسبوع|اسبوع)",
    "trimestre": r"(?:trimestre|quarter|(?:3|tlatha|thletha|trois|three|ثلاثة|ثلاث)\s+(?:chhour|chhor|mois|months|شهور|أشهر|اشهر))",
    "annee": r"(?:an|ann[ée]e|year|sana|3am|aam|العام|عام|السنة|سنة)",
    "n_mois": r"(?:\d+\s+(?:chhour|chhor|mois|months|شهور|أشهر|اشهر))",
}
_ADJECTIVES = {
    "mois": r"(?:mensuel\w*|monthly|chahri\w*|chhari\w*|shahri\w*|ch-hari\w*|شهري\w*)",
    "semaine": r"(?:hebdo\w*|weekly|jem3i\w*|osbou3i\w*|أسبوعي\w*|اسبوعي\w*)",
    "trimestre": r"(?:trimestriel\w*|quarterly|فصلي\w*)",
    "annee": r"(?:annuel\w*|yearly|annually|sanawi\w*|3amiy?\w*|سنوي\w*)",
}
_ORDER = ("trimestre", "n_mois", "semaine", "annee", "mois")  # most specific first


def _marker(label: str) -> str:
    parts = [_CONNECT + _UNITS[label]]
    if label in _ADJECTIVES:
        parts.append(_ADJECTIVES[label])
    if label == "mois":
        parts.append(r"mensualit[ée]s?")
    return "(?:" + "|".join(parts) + r")(?!\w)"


_AFTER = {label: re.compile(r"^\s*" + _marker(label), re.I) for label in _ORDER}
_BEFORE = {label: re.compile(_marker(label) + r"(?:\s+\w+){0,2}\s*(?:de|d'|of|:)?\s*$", re.I) for label in _ORDER}
_TRAILING_CONNECTOR_RE = re.compile(r"(?:\bpar\s*|/\s*)$", re.I)
_PERIODIC_DURATION_RE = re.compile(r"(?:tous\s+les|toutes\s+les|chaque|kol|koll|every|each|كل)\s*$", re.I)


# Arabic-Indic digits and the Derja/Arabic word for "thousand" are rewritten before parsing: the parser
# reads "3 mille dinar" and "3k dt" but not "3 alef dinar", "ألف دينار" or "٣٠٠٠ دينار".
_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")
_THOUSAND_WORD = r"(?:alef|alf|alaf|ellef|ألف|الف|آلاف|الاف|ألاف|الآف)"
_N_THOUSAND_RE = re.compile(r"(?<![\w.,])(\d+(?:[.,]\d+)?)\s*" + _THOUSAND_WORD + r"(?!\w)", re.I)
_ONE_THOUSAND_RE = re.compile(r"(?<![\w\d])" + _THOUSAND_WORD + r"(?=\s+(?:dinars?|dt|tnd|دينار|دنانير|د\.?\s?ت)(?!\w))", re.I)
# "-500", "credit -500" are negative; the dash of "500-1000" (range) and of "ب-3000" (Whisper writes the Arabic
# preposition bi- with a hyphen) are not: a minus sign follows a space, punctuation or the start, never a letter
# or a digit.
_NEGATIVE_RE = re.compile(r"(?:^|[^\w])[-−–]\s*$")

# A bare answer to an amount question (Dalila discovery._BARE, plus thousands words and an optional unit
# and period): "3000", "3 000", "3 mille", "3k", "3 alef", "٣٠٠٠", "3000 dinar", "50 fel chhar".
_BARE_RE = re.compile(
    r"^\s*(\d(?:[\d,.]|\s(?=\d))*)\s*(k|mille|milles|thousand)?\s*(?:dinars?|dinares|dinari|dt|tnd|دينار|دنانير|د\.?\s?ت)?"
    r"\s*(.*?)\s*[.!?؟]*\s*$",
    re.I,
)


# ------------------------------------------------------------------ spoken numbers -> digits (a pre-pass)
#
# Speech-to-text writes numbers as words ("khamsa miya dinar", "خمسة مية دينار", "mille cinq cents dinars").
# They are rewritten into digits BEFORE parse_quantities, which is not edited: its own logic (tunisian_millimes,
# explicit_dinar, needs_confirmation, alternatives) then runs untouched on "500 dinar", "5 mlayen"...
# French "un"/"une" are deliberately not numbers ("un crédit").

def _words(table: dict[int, str]) -> dict[str, int]:
    return {w: v for v, words in table.items() for w in words.split()}


_UNIT_WORDS = _words({
    1: "wahed wa7ed wehed we7ed waahed واحد",
    2: "zouz zouj thnin thnine tnin ithnin deux two زوز اثنين إثنين اثنان",
    3: "tlatha tletha thletha thlatha tlath trois three ثلاثة ثلاث ثلاثه",
    4: "arb3a arba3a arb3aa rab3a quatre four أربعة اربعة أربع اربعه",
    5: "khamsa 5amsa khamssa cinq five خمسة خمس خمسه",
    6: "setta sitta seta six ستة ست سته",
    7: "sab3a seb3a sab3aa sept seven سبعة سبع سبعه",
    8: "thmanya thmenya tmanya thmania huit eight ثمانية ثمنية ثمانيه",
    9: "tes3a tis3a tes3aa neuf nine تسعة تسع تسعه",
    10: "3achra achra 3ashra dix ten عشرة عشره",
})
_HUNDRED_WORDS = _words({100: "miya mya mia meya cent cents hundred hundreds مية مئة ميه مائة"})
_THOUSAND_WORDS = _words({1000: "alef alf alaf ellef mille milles thousand thousands ألف الف آلاف الاف ألاف الآف"})
_FIXED_WORDS = _words({
    200: "mitin mitine mitein ميتين مئتين مائتين",
    # Glued spoken hundreds, as Whisper writes them: خمسمية, khamsmiya...
    300: "tletmiya tlethmiya thlathmiya ثلاثمية ثلاثمائة تلتمية ثلثمية",
    400: "rab3amiya arba3miya ربعمية أربعمية اربعمية أربعمائة",
    500: "khamsmiya khamesmiya خمسمية خمسمائة خمسمئة",
    600: "settmiya setmiya ستمية ستمائة",
    700: "sab3amiya seb3amiya سبعمية سبعمائة",
    800: "thmenmiya thmanmiya ثمنمية ثمانمية ثمانمائة",
    900: "tes3amiya tis3amiya تسعمية تسعمائة",
    2000: "alfin alfine elfin ألفين الفين",
})
_CONNECTORS = {"w", "wa", "و", "et", "and"}  # English "one" is left out: "I would like one" is not 1
_TOKEN_RE = re.compile(r"[^\s.,;:!?؟،()]+")
_DIGIT_TOKEN_RE = re.compile(r"\d+(?:[.,]\d+)?")
_BARE_BIG_RE = re.compile(r"(?<!\w)(melyoun|malyoun|مليون|malyar|مليار)(?!\w)", re.I)


def _number_token(tok: str) -> Optional[tuple[str, float]]:
    """('unit'|'hundred'|'thousand'|'fixed'|'digit', value) for a number token, else None."""
    low = tok.lower()
    if low.startswith("و") and len(low) > 2 and _number_token(low[1:]):  # "وخمسة": and-five
        return _number_token(low[1:])
    # The preposition bi- glued to a number word, as Whisper writes it: "بثلاثة ألاف" = "with three thousand".
    for prefix in ("بـ", "ب"):
        rest = low[len(prefix):]
        if low.startswith(prefix) and len(rest) > 2 and not rest[0].isdigit():
            word = _number_token(rest)
            if word is not None:
                return word
    if _DIGIT_TOKEN_RE.fullmatch(low):
        return "digit", float(low.replace(",", "."))
    for kind, table in (("unit", _UNIT_WORDS), ("hundred", _HUNDRED_WORDS), ("thousand", _THOUSAND_WORDS),
                        ("fixed", _FIXED_WORDS)):
        if low in table:
            return kind, float(table[low])
    return None


def _compose(parts: list[tuple[str, float]]) -> float:
    """khamsa miya = 5*100; alef w khamsa miya = 1000 + 500; deux mille cinq cents = 2*1000 + 5*100."""
    total, current = 0.0, 0.0
    for kind, v in parts:
        if kind == "hundred":
            current = (current or 1) * 100
        elif kind == "thousand":
            total += (current or 1) * 1000
            current = 0.0
        elif kind == "fixed" and v >= 1000:
            total += v
        else:
            current += v
    return total + current


def spoken_numbers_to_digits(text: str) -> str:
    """Rewrite each run of number words (with "w" / "و" / "et" between them) into digits. A run made only of
    digits is left alone (its grouping is the parser's business). A bare melyoun / مليون / malyar / مليار with no
    number in front becomes "1 melyoun": one of them, then the parser decides millimes or dinars."""
    toks = list(_TOKEN_RE.finditer(text))
    out, last, i = [], 0, 0
    while i < len(toks):
        kind = _number_token(toks[i].group(0))
        if kind is None:
            i += 1
            continue
        j, parts, has_word, end = i, [], False, i
        while j < len(toks):
            tok = toks[j].group(0)
            gap = text[toks[j - 1].end():toks[j].start()] if j > i else ""
            if gap.strip():
                break  # punctuation between tokens ends the run
            nt = _number_token(tok)
            if nt is not None:
                parts.append(nt)
                has_word = has_word or nt[0] != "digit" or tok.lower().startswith("و")
                end = j
                j += 1
            elif tok.lower() in _CONNECTORS and j + 1 < len(toks) and _number_token(toks[j + 1].group(0)):
                j += 1
            else:
                break
        if has_word:
            out.append(text[last:toks[i].start()])
            out.append(_fmt(_compose(parts)))
            last = toks[end].end()
        i = end + 1
    out.append(text[last:])
    text = "".join(out)

    def _one(m: re.Match) -> str:
        before = text[:m.start()].rstrip()
        return m.group(0) if before and before[-1].isdigit() else "1 " + m.group(0)
    return _BARE_BIG_RE.sub(_one, text)


def normalize_amount_text(text: str) -> str:
    text = (text or "").translate(_DIGITS)
    text = spoken_numbers_to_digits(text)
    text = _N_THOUSAND_RE.sub(lambda m: _fmt(float(m.group(1).replace(",", ".")) * 1000), text)
    return _ONE_THOUSAND_RE.sub("1000", text)


def _fmt(v: float) -> str:
    return str(int(v)) if v == int(v) else str(v)


def _number(raw: str) -> Optional[float]:
    s = raw.strip().replace(" ", "")
    if re.fullmatch(r"\d{1,3}(?:[.,]\d{3})+", s):
        s = re.sub(r"[.,]", "", s)  # 3.000 / 3,000 = three thousand
    try:
        return float(s.replace(",", "."))
    except ValueError:
        return None


def bare_amount(text: str) -> Optional[tuple[float, Optional[str]]]:
    """(value, period) when the WHOLE message is an amount (with optional unit and period), else None.

    period is None (no period said), "mois", or another periodicity label. Only an answer to an amount
    question is read this way: the question asked decides whether it is a total or a monthly figure.
    A zero or negative amount is not an answer.
    """
    m = _BARE_RE.match(normalize_amount_text(text))
    if not m:
        return None
    value = _number(m.group(1))
    if value is None or value <= 0:
        return None
    if m.group(2):
        value *= 1000
    rest = m.group(3)
    if not rest:
        return value, None
    for label in _ORDER:
        p = _AFTER[label].match(rest)
        if p and not rest[p.end():].strip():
            if label == "n_mois":
                n = int(re.search(r"\d+", p.group(0)).group(0))
                return value, ("mois" if n == 1 else "trimestre" if n == 3 else f"{n} mois")
            return value, label
    return None


class Amounts(BaseModel):
    montant_total_dt: Optional[float] = None
    montant_mensuel_dt: Optional[float] = None
    duree_mois: Optional[int] = None
    periodicite_autre: Optional[str] = None  # "semaine" | "trimestre" | "annee" | "<N> mois"
    # From the parser, for the amount kept in a slot: how it was read (explicit_dinar, tunisian_millimes,
    # ambiguous_unit, ambiguous_separator...) and, when it cannot tell ("2 millions", "50.000 DT"), the candidate
    # values to put to the visitor before anything is recommended.
    interpretation_mode: Optional[str] = None
    needs_confirmation: bool = False
    confirm_slot: Optional[str] = None  # "montant_total_dt" | "montant_mensuel_dt"
    alternatives: list[float] = []


def _periodicity(text: str, raw_text: str, start: int, end: int) -> Optional[str]:
    """'mois', another periodicity label, or None (a one-off amount)."""
    connector = _TRAILING_CONNECTOR_RE.search(raw_text)  # parser may swallow "par " or "/" into the span
    after = (raw_text[connector.start():] if connector else "") + text[end:end + 40]
    before = text[max(0, start - 40):start]
    for label in _ORDER:
        m = _AFTER[label].match(after) or _BEFORE[label].search(before)
        if m:
            if label == "n_mois":
                n = int(re.search(r"\d+", m.group(0)).group(0))
                return "mois" if n == 1 else "trimestre" if n == 3 else f"{n} mois"
            return label
    return None


def extract_amounts(text: str) -> Amounts:
    """Total amount, monthly amount, duration in months and any non-monthly periodicity in `text`.

    The first amount of each kind wins. A zero or negative amount ("-500 dinar") is ignored, as if not
    stated: the parser drops the minus sign, and 500 would otherwise land inside a real band.
    """
    text = normalize_amount_text(text)
    parsed = parse_quantities(text)
    out = Amounts()
    for item in sorted(parsed.items, key=lambda it: it.start):
        if item.kind not in _MONEY_KINDS:
            continue
        if item.value <= 0 or _NEGATIVE_RE.search(text[max(0, item.start - 3):item.start]):
            continue
        period = _periodicity(text, item.raw_text, item.start, item.end)
        slot = None
        if period == "mois":
            if out.montant_mensuel_dt is None:
                out.montant_mensuel_dt = float(item.value)
                slot = "montant_mensuel_dt"
        elif period is not None:
            if out.periodicite_autre is None:
                out.periodicite_autre = period
        elif item.kind == "total_budget" and out.montant_total_dt is None:
            out.montant_total_dt = float(item.value)
            slot = "montant_total_dt"
        if slot and out.interpretation_mode is None:
            out.interpretation_mode = item.interpretation_mode
            if item.needs_confirmation and item.alternatives:
                out.needs_confirmation, out.confirm_slot = True, slot
                out.alternatives = [float(a["value"]) for a in item.alternatives]
    for d in sorted(parsed.durations, key=lambda it: it.start):
        if _PERIODIC_DURATION_RE.search(text[max(0, d.start - 20):d.start]):
            continue  # "tous les 3 mois" is a frequency, not a duration
        if d.unit == "months":
            out.duree_mois = int(d.value)
        elif d.unit == "years":
            out.duree_mois = int(d.value * 12)
        else:
            continue
        break
    return out
