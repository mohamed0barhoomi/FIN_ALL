"""Finance adapter over assistant.lang.quantities.parse_quantities (which is NOT edited).

The parser was written for industrial land: it reads "12 dinars par mois" as a price per square
metre and "300 dinar fel chhar" as a total budget. Here every amount is re-read in context:
a periodicity marker attached to it or right next to it makes it a MONTHLY amount, whatever kind
the parser gave it. Square metres never leave this module.
"""

from __future__ import annotations

import re
from typing import Optional

from pydantic import BaseModel

from assistant.lang.quantities import parse_quantities

_MONEY_KINDS = {"total_budget", "unit_price_m2"}

# Marker right AFTER the amount (the parser sometimes swallows "par " or "/" into the span, so the
# raw text and what follows are read together).
_MONTHLY_AFTER_RE = re.compile(
    r"^\s*(?:/\s*mois\b|/\s*month\b|par\s+mois\b|chaque\s+mois\b|mensuel\w*|monthly\b|per\s+month\b|a\s+month\b"
    r"|(?:fel|fil|fi|f|kol|koll)\s+(?:e?l?\s*)?(?:chhar|chahr|chhor|shhar)\b"
    r"|في\s+الشهر|في\s+شهر|كل\s+شهر|شهري\w*|بالشهر|للشهر)",
    re.I,
)
# Marker right BEFORE the amount ("mensualité de 300 DT", "kol chhar nkhalles 50 dinar").
_MONTHLY_BEFORE_RE = re.compile(
    r"(?:mensualit[ée]s?|mensuel\w*|chaque\s+mois|par\s+mois|monthly|(?:kol|koll)\s+(?:chhar|chahr)|كل\s+شهر|شهري\w*)"
    r"(?:\s+\w+){0,2}\s*(?:de|d'|of|:)?\s*$",
    re.I,
)
_TRAILING_CONNECTOR_RE = re.compile(r"(?:\bpar|/)\s*$", re.I)


class Amounts(BaseModel):
    montant_total_dt: Optional[float] = None
    montant_mensuel_dt: Optional[float] = None
    duree_mois: Optional[int] = None


def _is_monthly(text: str, raw_text: str, start: int, end: int) -> bool:
    # If the span ends in "par " or "/", the connector belongs to what follows.
    connector = _TRAILING_CONNECTOR_RE.search(raw_text)
    tail = raw_text[connector.start():] if connector else ""
    after = tail + text[end:end + 40]
    before = text[max(0, start - 40):start]
    return bool(_MONTHLY_AFTER_RE.match(after) or _MONTHLY_BEFORE_RE.search(before))


def extract_amounts(text: str) -> Amounts:
    """Return the total amount, the monthly amount and the duration in months found in `text`.

    The first amount of each kind wins. A total_budget with no periodicity marker stays a total;
    a unit_price_m2 with no periodicity marker is dropped (our domain has no square metres).
    """
    text = text or ""
    parsed = parse_quantities(text)
    total: Optional[float] = None
    monthly: Optional[float] = None
    for item in sorted(parsed.items, key=lambda it: it.start):
        if item.kind not in _MONEY_KINDS:
            continue
        value = float(item.value)
        if _is_monthly(text, item.raw_text, item.start, item.end):
            if monthly is None:
                monthly = value
        elif item.kind == "total_budget" and total is None:
            total = value
    duree: Optional[int] = None
    for d in sorted(parsed.durations, key=lambda it: it.start):
        if d.unit == "months":
            duree = int(d.value)
        elif d.unit == "years":
            duree = int(d.value * 12)
        else:
            continue
        break
    return Amounts(montant_total_dt=total, montant_mensuel_dt=monthly, duree_mois=duree)
