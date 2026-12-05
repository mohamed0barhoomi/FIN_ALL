"""PII scrubber: anonymize_text and its regexes, ported verbatim from Dalila backend/services/learning.py.

Nothing else from learning.py (it drags in the database and the ontology). Used before anything a visitor
wrote is written to disk (Phase 3: logs/unanswered.jsonl) and, from Phase 5, before any cloud call.
"""

from __future__ import annotations

import re
import unicodedata

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
RNE_RE = re.compile(r"\b(?:RNE\s*[:#\-]?\s*)?\d{7}[A-Z](?:/[A-Z0-9]+)*\b", flags=re.I)
INTL_PHONE_RE = re.compile(r"(?:\+|00)\d{1,3}[\s.\-]?(?:\d[\s.\-]?){7,12}\b")
CIN_LABELED_RE = re.compile(
    r"\b(?:CIN|C\.I\.N\.?|carte\s+d['’]identit[eé]|بطاقة\s+تعريف(?:\s+وطنية)?)\s*[:#\-n°]?\s*\d{8}\b",
    flags=re.I,
)
# Match ANY 8-digit identifier/phone (including leading 6 or 8 like 88123456),
# EXCEPT authoritative financial/area amounts immediately followed by currency/area units (e.g. "50 000 000 DT")!
EIGHT_DIGIT_ID_OR_PHONE_RE = re.compile(
    r"(?<!\d)\d{2}[\s.\-]?\d{3}[\s.\-]?\d{3}(?!\d)(?!\s*(?:dt|tnd|dinars?|m[²2]|m[eè]tres?|دينار|متر))",
    flags=re.I,
)

# Labeled or introduced personal names in FR / EN / AR / TN Arabizi (up to 5 name tokens)
NAME_LABELED_RE = re.compile(
    r"((?:^|[\s,;|(])(?:nom\s+et\s+pr[eé]nom|nom|pr[eé]nom|full\s+name|name|contact|promoteur|الاسم\s+واللقب|الاسم|اللقب)\s*[:=\-]\s*)"
    r"([A-Za-zÀ-ÖØ-öø-ÿ\u0600-\u06FF'\-]+(?:\s+[A-Za-zÀ-ÖØ-öø-ÿ\u0600-\u06FF'\-]+){0,4})",
    flags=re.I,
)
NAME_INTRO_RE = re.compile(
    r"(\b(?:je\s+m['’]appelle|mon\s+nom\s+est|moi\s+c['’]est|my\s+name\s+is|"
    r"(?:ana\s+)?(?:ismi|esmi|2ismi|smiti)|"
    r"اسمي|أنا\s+اسمي|انا\s+اسمي)\s+)"
    r"([A-Za-zÀ-ÖØ-öø-ÿ\u0600-\u06FF'\-]+(?:\s+[A-Za-zÀ-ÖØ-öø-ÿ\u0600-\u06FF'\-]+){0,4})",
    flags=re.I,
)
# R05: Catch unlabeled person names after 'Contactez', 'Contact', 'Pour', 'Mr/Mme/Mlle/Dr' (2+ Title-Case tokens)
_DOMAIN_PROPER_NOUNS = {
    "AFI", "APII", "APIA", "TIA", "FIPA", "ANPE", "GMG", "SICAD", "Dalila",
    "Tunis", "Ariana", "Ben", "Arous", "Manouba", "Nabeul", "Zaghouan", "Bizerte",
    "Beja", "Béja", "Jendouba", "Kef", "Siliana", "Sousse", "Monastir", "Mahdia",
    "Sfax", "Kairouan", "Kasserine", "Sidi", "Bouzid", "Gabes", "Gabès", "Medenine",
    "Médenine", "Tataouine", "Gafsa", "Tozeur", "Kebili", "Kébili", "Mghira",
    "Soliman", "Sbikha", "Utique", "Zarzis", "Tunisie", "Tunisia", "Grand", "Zone",
}
NAME_UNLABELED_CONTEXT_RE = re.compile(
    r"(\b(?i:contactez|contact|contacter|pour|de\s+la\s+part\s+de|m\.|mr\.?|mme\.?|mlle\.?|dr\.?)\s+)"
    r"([A-ZÀ-ÖØ-Ý][a-zà-öø-ÿ'\-]{1,24}(?:\s+[A-ZÀ-ÖØ-Ý][a-zà-öø-ÿ'\-]{1,24}){1,3})"
)


def _normalize_unicode_digits(text: str) -> str:
    """Convert all Unicode decimal digits (e.g. Arabic-Indic ٠-٩, Persian ۰-۹) to ASCII 0-9."""
    out: list[str] = []
    for ch in text:
        if ch.isdigit() and not ch.isascii():
            try:
                out.append(str(unicodedata.digit(ch)))
                continue
            except ValueError:
                pass
        out.append(ch)
    return "".join(out)


def _scrub_unlabeled_person_match(m: re.Match[str]) -> str:
    prefix, name_span = m.group(1), m.group(2)
    tokens = name_span.split()
    if all(tok in _DOMAIN_PROPER_NOUNS for tok in tokens):
        return m.group(0)
    return f"{prefix}[NOM]"


def anonymize_text(text: str) -> str:
    """Strictly strip personal names (labeled & contextual), Tunisian/intl phones, 8-digit CIN/IDs, emails, and RNE IDs (BNF16, R05)."""
    if not text:
        return ""
    s = _normalize_unicode_digits(text)
    s = EMAIL_RE.sub("[EMAIL]", s)
    s = RNE_RE.sub("[RNE]", s)
    s = INTL_PHONE_RE.sub("[TEL]", s)
    s = CIN_LABELED_RE.sub("[CIN]", s)
    s = EIGHT_DIGIT_ID_OR_PHONE_RE.sub("[ID_OR_TEL]", s)
    s = NAME_LABELED_RE.sub(r"\1[NOM]", s)
    s = NAME_INTRO_RE.sub(r"\1[NOM]", s)
    s = NAME_UNLABELED_CONTEXT_RE.sub(_scrub_unlabeled_person_match, s)
    return re.sub(r"\s+", " ", s).strip()
