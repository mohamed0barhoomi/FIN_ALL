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


class Amounts(BaseModel):
    montant_total_dt: Optional[float] = None
    montant_mensuel_dt: Optional[float] = None
    duree_mois: Optional[int] = None
    periodicite_autre: Optional[str] = None  # "semaine" | "trimestre" | "annee" | "<N> mois"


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

    The first amount of each kind wins.
    """
    text = text or ""
    parsed = parse_quantities(text)
    out = Amounts()
    for item in sorted(parsed.items, key=lambda it: it.start):
        if item.kind not in _MONEY_KINDS:
            continue
        period = _periodicity(text, item.raw_text, item.start, item.end)
        if period == "mois":
            if out.montant_mensuel_dt is None:
                out.montant_mensuel_dt = float(item.value)
        elif period is not None:
            if out.periodicite_autre is None:
                out.periodicite_autre = period
        elif item.kind == "total_budget" and out.montant_total_dt is None:
            out.montant_total_dt = float(item.value)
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
