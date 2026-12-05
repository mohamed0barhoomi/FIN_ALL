"""advice_requested + its three regexes, copied from Dalila backend/services/discovery.py. One change (FinAll,
5 December 2026): the advise stem also takes a leading t ("chnowa tans7ni?", the Tunisian test list)."""

from __future__ import annotations

import re

# "Advise me / suggest / choose for me", recognised by VERB STEMS rather than fixed spellings, because Tunisian
# Arabizi vowels and suffixes vary freely: i9tarih, i9tara7, n9tare7li, 9tara7li, ansahni, insa7ni, nas7ni, nasi7a,
# ikhtarli, 5tarli, اقترح, اقترحلي, انصحني, نصيحة, اختارلي, رشحلي, propose-moi, conseillez, recommend, suggest...
_ADVICE_TOKEN_RE = re.compile(
    r"^(?:"
    r"[aeiyt]?n?[aeiy]?9t[aeiy]?r?[aeiy]?[7h]\w{0,4}"                   # suggest   (اقترح): i9tarih, n9tare7li, t9ta7li
    r"|t?[aeiy]?n[aeiy]?s[aeiy]?[7h]\w{0,4}"                              # advise    (انصح):  ansahni, nas7ni, tans7ni
    r"|[aeiy]?(?:5|kh)t[aeiy]?r(?:li|lna|ni|lek|lha)?"                   # choose    (اختار): ikhtarli, 5tarli
    r"|ra?ch[ae]?7(?:li|lna|ni)?"                                         # nominate  (رشح):   rache7li
    r"|propos\w*|conseill?\w*|recommand\w*|sugg[eè]r\w*|choisi[rstz]?\w*|orient\w*"
    r"|recommend\w*|suggest\w*|advi[cs]e\w*|pick|choose"
    r")$",
    re.I,
)
_ADVICE_ARABIC_RE = re.compile(r"(?:^|[\s،,])(?:[اتني]?قترح|[اتن]?نصح|نصيح|[اتن]?ختار|اخترلي|[اتن]?رشح)", re.I)
_ADVICE_PHRASE_RE = re.compile(
    r"\b(?:enti|inti|nti|toi|vous|you)\s+(?:9arrer|9arer|e5tar|ikhtar|choisis|choisissez|d[ée]cide[sz]?|decide|pick|choose)\b"
    r"|\b(?:à|a)\s+(?:toi|vous)\s+de\s+(?:voir|choisir|d[ée]cider)\b|\bup\s+to\s+you\b|\bwhatever\s+you\s+(?:think|suggest|recommend)\b"
    r"|\bkima\s+t(?:7eb|chouf|ra)\b|\b(?:what|which)\s+(?:do\s+you|would\s+you)\s+(?:recommend|suggest|advise)\b"
    r"|\bt(?:9tara7|9tare7|ansa7|ansah)\w*\s+(?:3lia|3liya|3liy|3lina)\b|إنت\s+قرر|انت\s+قرر|كيما\s+تحب"
    # Asking for an OPINION, delegating the choice, or trusting Dalila (no advice verb needed).
    r"|\b(?:chnoua|chnowa|chnou|a3tini|9olli|qolli)\s+ra2y(?:ek|ik)\b|\bra2yek\b|\bchouf\s+(?:enti|inti|nti)\b|\b(?:chnoua|chnowa)\s+t9(?:o|ou)l+i\b|\bwin\s+t9(?:o|ou)l+i\b"
    r"|\b9olli\s+(?:enti|inti)\b|\b(?:enti|inti)\s+9olli\b|\bwin\s+(?:n(?:emchi|7el|7ot)|a7sen|ahsen)\b|\ba7sen\s+(?:blasa|wilaya|zone|jiha|7aja)\b"
    r"|\b(?:tu\s+as|t['’]as|vous\s+avez|avez[\s-]vous)\s+(?:une\s+)?(?:id[ée]e|avis|suggestion|conseil)s?\b|\bje\s+(?:te|vous)\s+fais\s+confiance\b"
    r"|\bvotre\s+avis\b|\bton\s+avis\b|\bqu['’]en\s+penses[\s-]tu\b|\baide[\s-]moi\s+[àa]\s+(?:choisir|d[ée]cider|trouver)\b"
    r"|\b(?:quel(?:le)?s?|lequel|laquelle|which|what)\b[^.?!]{0,35}\b(?:meilleur(?:e|s)?|mieux|best|better|ideal|idéale?)\b"
    r"|\bwhere\s+(?:should|would|do\s+you\s+suggest)\b|\b(?:i\s+)?trust\s+you\b|\byour\s+call\b|\bwhichever\s+you\b|\bany\s+(?:suggestions?|ideas?|advice|recommendations?)\b"
    r"|\bhelp\s+me\s+(?:choose|pick|decide|find)\b|\bwhat\s+do\s+you\s+think\b"
    r"|شوف\s+(?:إنت|انت|انتي|إنتي)|وين\s+(?:تقلي|تقولي|تنصح)|(?:شنوة|شنو|ما)\s+(?:رأيك|رايك)|رأيك|رايك|نصيحتك|تنصحني|بماذا\s+تنصح|"
    r"(?:أحسن|احسن|أفضل|افضل)\s+(?:ولاية|بلاصة|منطقة|جهة|مكان)|نثق\s+فيك|نتيق\s+فيك|اختر\s+(?:لي|إنت|انت)",
    re.I,
)


def advice_requested(message: str) -> bool:
    """The visitor asks Dalila to suggest / advise / choose for them (any language, any spelling)."""
    text = message or ""
    if _ADVICE_PHRASE_RE.search(text) or _ADVICE_ARABIC_RE.search(text):
        return True
    tokens = re.findall(r"[a-z0-9éèàçù]+", text.casefold())
    return any(_ADVICE_TOKEN_RE.match(tok) for tok in tokens if 3 <= len(tok) <= 14)
