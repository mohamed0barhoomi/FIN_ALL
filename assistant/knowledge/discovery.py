"""Discovery: read a message into need slots, classify the intent, decide the next question. All in code.

Keywords are matched on tokens AFTER the Derja language layer (store.query_tokens): accents folded,
Arabic article stripped, Arabizi normalised and bridged to canonical French where the lexicon knows it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal, Optional

from assistant.knowledge.amounts import bare_amount, extract_amounts
from assistant.knowledge.store import (Categorie, Need, Notion, _fold, _keyword_forms, notion_matches, query_tokens,
                                       register_vocabulary, search_notions, substring_hit)
from assistant.lang.conversation_intents import classify as small_talk_classify

# ------------------------------------------------------------------ lexicons (folded tokens)

def _lex(words: str) -> frozenset[str]:
    """Fold lexicon words exactly like query tokens (accents and hamza marks dropped, ال stripped)."""
    out = set()
    for w in words.split():
        f = _fold(w)
        out.add(f[2:] if f.startswith("ال") and len(f) > 3 else f)
    return frozenset(out)


TYPE_WORDS: dict[str, frozenset[str]] = {
    "credit": _lex("""credit credits microcredit microcredits pret prets loan loans microloan emprunt emprunter
        financement financer kridi krid kredi kridit 9ardh 9ard qard selfa tsallef nsallef netsallef
        قرض قروض كريدي سلفة سلفه تمويل"""),
    "epargne": _lex("""epargne epargner economies economiser savings saving tawfir twaffer nwaffer twfir
        ادخار توفير نوفر نلم"""),
    "assurance": _lex("""assurance assurances assurer insurance insure ta2min t2amin taamin tamin
        تأمين تامين التأمين"""),
    "paiement": _lex("""paiement paiements payment payments wallet ewallet portefeuille virement transfert transfer
        ma7fadha ma7fdha mahfadha محفظة محفظه تحويل"""),
}
NEED_VERBS = _lex("""veux voudrais voudrai souhaite souhaiterais aimerais cherche besoin demander obtenir avoir
    want need looking like get apply
    n7eb nheb n7ib nhab n7ebb yalzemni lazemni ylzemni n7taj nest7a9 nest7a9ou nlawej nlawaj na5ou nakhou nekhou
    نحب نحتاج يلزمني لازمني نستحق أريد اريد احتاج أحتاج نلوج ناخو ناخذ""")
# "Protect X" names an insurance need and its object: "nheb nehmi l pc" -> assurance, sous_type "pc".
PROTECT_VERBS = _lex("""nehmi n7mi nahmi t7mi ne7mi proteger protege protect assurer insure نحمي تحمي يحمي""")
QUESTION_WORDS = _lex("""chnowa chnoua chnou chnia chniya chneya chnya quoi quest what explain explique expliquer
    definition signifie veut ya3ni kifech kifeh comment how
    شنوة شنوه شنية شنيه ما ماهو ماهي يعني كيفاش""")
AFFIRM = _lex("oui ouais yes ok okay ey eyh ih iyeh behi ba7i d'accord daccord نعم اي ايه باهي")

SOUS_TYPES: dict[str, frozenset[str]] = {
    "sante": _lex("sante health maladie medical medicale soins sa77a sa7a sahha tbib mardh صحة صحه صحي مرض طبيب"),
    "vie": _lex("vie deces life دفن وفاة حياة"),
    "agricole": _lex("agricole agriculture recolte recoltes betail troupeau fla7a falaha فلاحة فلاحه صابة"),
    "habitation": _lex("habitation maison logement home house dar دار منزل"),
    "accident": _lex("accident accidents ksida حادث"),
}
PROFILS: dict[str, frozenset[str]] = {
    "artisan": _lex("artisan artisane artisans craftsman 7rayfi 7arfi 7erfi حرفي حرفية"),
    "agriculteur": _lex("agriculteur agricultrice farmer fella7 fellah fla7 فلاح فلاحة"),
    "etudiant": _lex("etudiant etudiante student talib taliba طالب طالبة"),
    "commercant": _lex("commercant commercante shopkeeper trader tajer tejer تاجر تاجرة"),
    "femme": _lex("femme woman mra imra2a مرا مرأة امرأة"),
}
register_vocabulary(w for lex in (*TYPE_WORDS.values(), *SOUS_TYPES.values(), *PROFILS.values()) for w in lex)

GOUVERNORATS = {
    "tunis": ("tunis", "تونس العاصمة"), "ariana": ("ariana", "أريانة", "اريانة"), "ben arous": ("ben arous", "بن عروس"),
    "manouba": ("manouba", "منوبة"), "nabeul": ("nabeul", "نابل"), "zaghouan": ("zaghouan", "زغوان"),
    "bizerte": ("bizerte", "بنزرت"), "beja": ("beja", "باجة"), "jendouba": ("jendouba", "جندوبة"),
    "kef": ("le kef", "kef", "الكاف"), "siliana": ("siliana", "سليانة"), "sousse": ("sousse", "سوسة"),
    "monastir": ("monastir", "المنستير"), "mahdia": ("mahdia", "المهدية"), "sfax": ("sfax", "صفاقس"),
    "kairouan": ("kairouan", "القيروان"), "kasserine": ("kasserine", "القصرين"), "sidi bouzid": ("sidi bouzid", "سيدي بوزيد"),
    "gabes": ("gabes", "قابس"), "medenine": ("medenine", "مدنين"), "tataouine": ("tataouine", "تطاوين"),
    "gafsa": ("gafsa", "قفصة"), "tozeur": ("tozeur", "توزر"), "kebili": ("kebili", "قبلي"),
}
_AGE_RE = re.compile(
    r"(?:\bj['’ ]?ai|\bage\s+de|\b[aâ]g[ée]e?\s+de|\b3omri|\bomri|\bi\s+am|\bi['’]m|\baged)\s*(\d{2})\s*(?:ans|years|sna|3am)?\b"
    r"|عمري\s*(\d{2})",
    re.I,
)

def _phrases(*words: str) -> re.Pattern:
    """Whole-word phrases matched on folded text (accents dropped, lower case). Inside a phrase, a space, an
    apostrophe (' or ’) or a hyphen all match any run of those: "qu'est-ce", "qu’est ce", "qu est-ce"."""
    sep = r"[\s'’\-]+"
    alts = sorted((sep.join(re.escape(part) for part in re.split(r"[\s'’\-]+", _fold(w)) if part) for w in words),
                  key=len, reverse=True)
    return re.compile(r"(?<!\w)(?:" + "|".join(alts) + r")(?!\w)")


# "What do I gain / why should I / cash or ...": an avantage question, classified before besoin (user list).
AVANTAGE_RE = _phrases(
    "chnowa nestafed", "chnoua nestafed", "ch3andi feha", "3lech", "3alech", "3lach", "7achti", "khir wala",
    "cash wala", "wa9tech lezem",
    "شنوة نستفيد", "شنوه نستفيد", "علاش", "خير ولا", "كاش ولا", "شنية الفايدة", "شنيه الفايدة",
    "pourquoi", "quel interet", "qu'est-ce que ca m'apporte", "ca m'apporte quoi", "ca sert a quoi", "cash ou",
    "especes ou", "liquide ou",
    "why should i", "what do i gain", "what's the point", "whats the point", "cash or")
# Paying in cash, as a stated need ("nkhalles bel cash", "payer en espèces", "بالكاش").
CASH_RE = _phrases("cash", "bel cash", "kech", "kach", "especes", "en liquide", "كاش", "بالكاش", "نقدا", "نقدي",
                   "in cash")
# "Is there / do you have X?": a request, like a need verb (Arabizi famma, Arabic فما).
REQUEST_RE = _phrases("famma", "fama", "fema", "فما", "فمة", "فمّا", "3andkom", "عندكم",
                      "est-ce qu'il y a", "y a-t-il", "il y a", "existe-t-il", "avez-vous", "vous avez",
                      "is there", "are there", "do you have")
# "Explain / I want to know": with a product word, a notion question, never a need (user list, live run).
EXPLAIN_RE = _phrases(
    "fasarli", "fasser", "fassarli", "fasserli", "na3ref", "n3ref", "n7eb na3ref", "nheb na3ref", "chnowa", "chniya",
    "ya3ni", "3alech ma3neha", "a3tini ma3loumat", "ahkili", "a7kili", "ahkilna", "chnya", "chneya", "chnia",
    "احكيلي", "إحكيلي",
    "فسرلي", "فسّرلي", "فسر", "نحب نعرف", "شنوة", "شنية", "يعني", "معناها",
    "explique", "explique-moi", "expliquez", "expliquez-moi", "c'est quoi", "qu'est-ce que", "qu'est-ce qu'un",
    "qu'est-ce qu'une", "je veux savoir", "parle-moi de", "parlez-moi de",
    "explain", "what is", "what are", "tell me about", "i want to know")
# The Arabizi explain-verbs are Tunisian whatever else the sentence holds: "fasarli tawa les micro_assurances" reads as
# French to language.py (no digit, "les"); our own marker list decides (assistant/lang untouched).
EXPLAIN_ARABIZI_RE = _phrases("fasarli", "fasser", "fassarli", "fasserli", "na3ref", "n3ref", "chnowa", "chniya",
                              "chnya", "chneya", "chnia", "ya3ni", "ma3neha", "a3tini ma3loumat", "ahkili", "a7kili",
                              "ahkilna")
# Greetings our own layer recognises (assistant/lang is not touched): Tunisian and Arabic forms.
GREET_RE = _phrases("salam", "salem", "slm", "assalam", "assalamou", "salamou", "aleikoum", "alaykoum", "alikoum",
                    "3aslema", "aslema", "salam alaykoum", "salam aleikoum", "سلام", "السلام", "سلام عليكم",
                    "السلام عليكم", "عسلامة")
GREET_LATIN_RE = _phrases("salam", "salem", "slm", "assalam", "assalamou", "salamou", "aleikoum", "alaykoum",
                          "alikoum", "3aslema", "aslema")


# Courtesy phrases, each list tagged with its language (user, live run: "ahla bik" was answered in French). A
# message of three words or fewer made only of these decides the reply style on its own (pipeline.resolve_style),
# langdetect is not consulted; it never overrides a style the session already has. Tunisian in Latin letters ->
# arabizi, in Arabic letters -> Derja in Arabic script. assistant/lang untouched.
CourtesyKind = Literal["greet", "wellbeing", "thanks", "bye", "yesno"]
COURTESY: dict[tuple[str, CourtesyKind], tuple[str, ...]] = {
    ("tn", "greet"): (
        "ahla", "ahla bik", "ahla bikom", "ahla w sahla", "ahlan", "ahlan wa sahlan", "ahlen", "marhba", "marhba bik",
        "marhba bikom", "marhaba", "mar7ba", "aslema", "3aslema", "asslema", "3asslema", "aslama", "sbe7 el khir",
        "sba7 el khir", "sbah el khir", "sbe7 lkhir", "sba7 lkhir", "sabah el khir", "sba7 enour", "msa el khir",
        "msa el kheir", "mse el khir", "msa lkhir", "salam", "salem", "slm", "salam alaykoum", "salam aleikoum",
        "assalam", "assalamou alaykoum", "salamou alaykoum",
        "أهلا", "اهلا", "أهلا بيك", "أهلا بيكم", "أهلا وسهلا", "أهلين", "مرحبا", "مرحبا بيك", "مرحبا بيكم", "مرحبه",
        "عسلامة", "عسلامه", "اسلامة", "صباح الخير", "صباح النور", "صباح الخير عليكم", "مساء الخير", "مسا الخير",
        "سلام", "السلام", "سلام عليكم", "السلام عليكم", "السلام عليكم ورحمة الله"),
    ("tn", "wellbeing"): (
        "labes", "labas", "la bes", "labes 3lik", "labes alik", "chna7welek", "ch7welek", "chnahwalek", "chnowa a7welek",
        "chniya a7welek", "3aslamtek", "aslamtek", "kifech 7alek", "kif 7alek", "chna7wel", "chnahwel", "labes 3likom",
        "لاباس", "لا باس", "لاباس عليك", "شنحوالك", "شنوة أحوالك", "شنية أحوالك", "عسلامتك", "كيفاش حالك", "كيف حالك"),
    ("tn", "thanks"): (
        "barcha choukran", "choukran", "chokran", "choukran barcha", "y3aychek", "ya3aychek", "3aychek", "y3aychkom",
        "barakallah", "barakallahou fik", "baraka allah fik", "ya3tik essa7a", "y3tik sa7a", "ya3tik sa7a",
        "merci barcha", "mersi barcha", "merci barsha", "mersi",
        "شكرا", "شكرا برشا", "برشا شكرا", "يعيشك", "يعيشكم", "بارك الله فيك", "بارك الله", "يعطيك الصحة", "مرسي"),
    ("tn", "bye"): (
        "bislama", "besslama", "beslama", "bisslama", "b slama", "filemen", "fi amen", "fi amen allah", "yarhamk",
        "ya7fdhek", "nchoufek", "bislema",
        "بسلامة", "بالسلامة", "في الأمان", "فالأمان", "في أمان الله", "يرحمك", "نشوفك"),
    ("tn", "yesno"): (
        "ey", "eyh", "eyeh", "aya", "ayya", "na3am", "la", "le", "lé", "mahouwa", "mahou", "behi", "behy", "sa7a",
        "إيه", "ايه", "اي", "اية", "آيا", "ايا", "نعم", "لا", "لالا", "ماهو", "باهي", "صحة"),
    ("fr", "greet"): ("bonjour", "bonsoir", "salut", "coucou", "bonjour madame", "bonjour monsieur", "bonne journee",
                      "bonne soiree", "enchante", "enchantee"),
    ("fr", "wellbeing"): ("ca va", "comment ca va", "comment allez-vous", "vous allez bien", "ca va bien"),
    ("fr", "thanks"): ("merci", "merci beaucoup", "merci bien", "je vous remercie", "c'est gentil"),
    ("fr", "bye"): ("au revoir", "a bientot", "a plus", "bonne nuit", "a demain"),
    ("fr", "yesno"): ("oui", "non", "d'accord", "bien sur", "pas du tout", "si"),
    ("en", "greet"): ("hello", "hi", "hey", "good morning", "good evening", "good afternoon", "hi there", "hello there",
                      "greetings"),
    ("en", "wellbeing"): ("how are you", "how are you doing", "how is it going", "how's it going", "what's up"),
    ("en", "thanks"): ("thanks", "thank you", "thanks a lot", "thank you very much", "many thanks", "cheers"),
    ("en", "bye"): ("bye", "goodbye", "see you", "see you later", "bye bye", "good night", "take care"),
    ("en", "yesno"): ("yes", "no", "yeah", "yep", "nope", "sure", "of course", "not really"),
}
# Words that may come with a courtesy phrase without making it something else ("ahla bik khouya", "merci madame").
_COURTESY_ADDRESS = {
    "tn": ("khouya", "khoya", "khou", "khti", "okhti", "o5ti", "sahbi", "sa7bi", "ya", "jma3a", "el kol", "lkol",
           "barcha", "barsha", "3lik", "3likom", "bik", "خويا", "اختي", "صاحبي", "يا", "جماعة", "الكل", "برشا"),
    "fr": ("madame", "monsieur", "mademoiselle", "a tous", "tout le monde", "beaucoup", "bien"),
    "en": ("there", "everyone", "all", "so much", "very much", "a lot"),
}
_COURTESY_ORDER: tuple[CourtesyKind, ...] = ("greet", "wellbeing", "thanks", "bye", "yesno")
_COURTESY_PHRASES = sorted(((_fold(w), lang, kind) for (lang, kind), ws in COURTESY.items() for w in ws),
                           key=lambda t: len(t[0]), reverse=True)
_COURTESY_RE = {f: _phrases(f) for f, _, _ in _COURTESY_PHRASES}
_ADDRESS_RE = {lang: _phrases(*ws) for lang, ws in _COURTESY_ADDRESS.items()}


@dataclass(frozen=True)
class Courtesy:
    lang: str            # tn | fr | en
    kind: CourtesyKind
    arabic: bool         # written in Arabic letters


def courtesy(text: str) -> Optional[Courtesy]:
    """A message of 1-3 words made ONLY of courtesy phrases of ONE language (plus terms of address), else None.
    Longest phrase first, so "merci barcha" is Tunisian before "merci" is French."""
    raw = (text or "").strip()
    words = re.findall(r"[^\W_]+(?:['’\-][^\W_]+)*", raw)
    if not 1 <= len(words) <= 3:
        return None
    rest = " " + _fold(raw) + " "
    found: list[tuple[str, CourtesyKind]] = []
    for f, lang, kind in _COURTESY_PHRASES:
        rx = _COURTESY_RE[f]
        if rx.search(rest):
            found.append((lang, kind))
            rest = rx.sub(" ", rest)
    langs = {lang for lang, _ in found}
    if len(langs) != 1:
        return None
    lang = langs.pop()
    rest = _ADDRESS_RE[lang].sub(" ", rest)
    if re.search(r"[^\W_]", rest):
        return None  # something else is in the message: not a courtesy phrase alone
    kinds = {k for _, k in found}
    kind = next(k for k in _COURTESY_ORDER if k in kinds)
    return Courtesy(lang, kind, bool(re.search("[\u0600-\u06FF]", raw)))


def is_greeting(text: str) -> bool:
    return bool(GREET_RE.search(_fold(text or "")))


def strip_greeting(text: str) -> str:
    return GREET_RE.sub(" ", _fold(text or "")).strip(" ,.!؟?;:")


_QUESTION_RE = re.compile(r"\bqu['’ ]?est[- ]ce\b|\bc['’ ]?est\s+quoi\b|\bca\s+veut\s+dire\b|\bwhat\s+(?:is|does)\b", re.I)

Discriminator = Literal["type", "montant_credit", "assurance_quoi", "montant_epargne", "par_mois"]
MAX_QUESTIONS = 2


@dataclass
class Extraction:
    tokens: set[str] = field(default_factory=set)
    type: Optional[Categorie] = None
    sous_type: Optional[str] = None
    profil: Optional[str] = None
    region: Optional[str] = None
    age: Optional[int] = None
    montant_total_dt: Optional[float] = None
    montant_mensuel_dt: Optional[float] = None
    duree_mois: Optional[int] = None
    periodicite_autre: Optional[str] = None
    interpretation_mode: Optional[str] = None  # how the parser read the amount (tunisian_millimes, ...)
    needs_confirmation: bool = False  # the parser could not tell: ask before recommending
    confirm_slot: Optional[str] = None
    alternatives: list[float] = field(default_factory=list)
    cash: Optional[bool] = None
    need_verb: bool = False
    question_word: bool = False
    affirm: bool = False
    avantage: bool = False  # "why should I / what do I gain / cash or wallet"
    explain: bool = False  # "fasarli", "na3ref", "explique-moi", "what is", "tell me about"...
    greeting: bool = False

    @property
    def has_amount(self) -> bool:
        return any(v is not None for v in (self.montant_total_dt, self.montant_mensuel_dt, self.periodicite_autre))

    @property
    def has_slot(self) -> bool:
        return self.has_amount or any(v is not None for v in (self.type, self.sous_type, self.profil, self.region, self.age,
                                                              self.cash))


def _first(lexicons: dict[str, frozenset[str]], tokens: set[str]) -> Optional[str]:
    for key, words in lexicons.items():
        if tokens & words:
            return key
    for key, words in lexicons.items():  # exact matches win; then a keyword glued inside a token ("نفكريدي")
        if any(substring_hit(w, tokens) for w in words):
            return key
    return None


def detect_type(text: str) -> Optional[Categorie]:
    return _first(TYPE_WORDS, query_tokens(text))  # type: ignore[return-value]


def extract(text: str) -> Extraction:
    text = text or ""
    ex = Extraction(tokens=query_tokens(text))
    folded = _fold(text)
    age_m = _AGE_RE.search(text)
    if age_m:
        age = int(age_m.group(1) or age_m.group(2))
        if 16 <= age <= 99:
            ex.age = age
            text = text[:age_m.start()] + " " + text[age_m.end():]  # "j'ai 35 ans" is not a 35-year duration
    a = extract_amounts(text)
    ex.montant_total_dt, ex.montant_mensuel_dt = a.montant_total_dt, a.montant_mensuel_dt
    ex.duree_mois, ex.periodicite_autre = a.duree_mois, a.periodicite_autre
    ex.interpretation_mode, ex.needs_confirmation = a.interpretation_mode, a.needs_confirmation
    ex.confirm_slot, ex.alternatives = a.confirm_slot, list(a.alternatives)
    ex.type = _first(TYPE_WORDS, ex.tokens)  # type: ignore[assignment]
    ex.sous_type = _first(SOUS_TYPES, ex.tokens)
    if ex.tokens & PROTECT_VERBS:
        ex.type = ex.type or "assurance"  # type: ignore[assignment]
        if ex.sous_type is None:
            ex.sous_type = free_answer(text) or None  # the object, quoted back if no fiche covers it
    if ex.type == "assurance" and ex.sous_type is None:
        # "n7eb assurance voiture": the visitor named what to insure. Never silently assume the one insurance we
        # have covers it: the object becomes the criterion, and the honest no-match fires if nothing matches.
        ex.sous_type = named_object(text)
    ex.profil = _first(PROFILS, ex.tokens)
    for key, names in GOUVERNORATS.items():
        if any(re.search(r"(?<!\w)" + re.escape(_fold(n)) + r"(?!\w)", folded) for n in names):
            ex.region = key
            break
    ex.need_verb = bool(ex.tokens & NEED_VERBS) or bool(REQUEST_RE.search(folded))
    ex.cash = True if CASH_RE.search(folded) else None
    ex.avantage = bool(AVANTAGE_RE.search(folded))
    ex.explain = bool(EXPLAIN_RE.search(folded))
    ex.greeting = bool(GREET_RE.search(folded))
    ex.question_word = bool(ex.tokens & QUESTION_WORDS) or "?" in text or "؟" in text or bool(_QUESTION_RE.search(folded))
    ex.affirm = bool(ex.tokens & AFFIRM)
    return ex


# What a bare amount means, decided by the question that is waiting for an answer.
_BARE_MEANS = {"montant_credit": "montant_total_dt", "montant_epargne": "montant_mensuel_dt",
               "assurance_quoi": "montant_mensuel_dt", "par_mois": "montant_mensuel_dt",
               # Confirming an ambiguous amount: the slot it was going into.
               "confirm_montant_total_dt": "montant_total_dt", "confirm_montant_mensuel_dt": "montant_mensuel_dt"}


_NATURAL = {"credit": "montant_credit", "epargne": "montant_epargne", "assurance": "assurance_quoi"}


def natural_question(categorie: Optional[str]) -> Optional[str]:
    """The amount question a product family implies, for a bare amount with no question pending."""
    return _NATURAL.get(categorie or "")


# Words around the thing to protect in a free answer: "nheb nehmi l pc" -> "pc".
_FILLER = _lex("""nheb n7eb n7ib nhab t7eb nehmi n7mi nahmi t7mi ne7mi protect protege proteger assurer assure insure
    je veux voudrais j aimerais i want would like to my mon ma mes le la les l el e de du des un une a an the for pour
    bech bach ta2min assurance insurance نحب نحمي تحمي باش ال تأمين""")


# Size and quality adjectives (user list, live run: "assurance sghira" -> "nothing covers sghira"). Never the thing
# to protect, never a filter criterion: "assurance sghira" is a micro-insurance, not insurance for "small".
ADJECTIVES = _lex("""sghira sghir sghar kbira kbir kbar rkhisa rkhis ghalia ghali mlih mli7 mliha mli7a behia behi
    3adiya 3adi 3adya normale normal ordinaire
    petite petit petites petits grande grand pas chere cher bon marche
    small little big cheap regular ordinary
    صغير صغيرة كبير كبيرة رخيص رخيصة غالي غالية مليح مليحة عادي عادية""")


def free_answer(text: str) -> str:
    """The object of a free-text answer, short, to quote back to the visitor ("" when only filler words or
    adjectives)."""
    words = [w for w in re.findall(r"[^\W_]+", text or "") if _fold(w) not in _FILLER | ADJECTIVES]
    return " ".join(words)[:40]


# Words that start a clause or qualify the request after "insurance", not an object to insure.
_NOT_AN_OBJECT = _FILLER | NEED_VERBS | QUESTION_WORDS | AFFIRM | ADJECTIVES | _lex("""
    que qui qu quel quelle dont avec sans pas chere cher pour payer paye bon bonne
    i you we that which can could any some one good cheap with without please about me tell of on at in sur
    ne9dar n9der nnajem najjem nejjem nejem najem nnajjem nkhalles nkhales nkhalless n5alles ykoun famma fama
    w wala walla ou or et and ki kif bel bil b fi fil 3la 3al m3a ma3a mte3 mta3 mtaa
    نجم ننجم نقدر نخلص نخلصو اللي الي فما فيه في على مع متاع و ولا ب""")


_BRIDGE = _lex("pour ma mon mes de du des la le l el e for my the of on 3la 3al على لل")


def named_object(text: str) -> Optional[str]:
    """What the visitor names next to an insurance word: "assurance voiture", "ta2min karhba", "car insurance".

    The word right after the insurance word (or, in English, right before "insurance"), unless it is grammar,
    a verb, a known word or a number. None when nothing is named ("famma ta2min ne9dar nkhalles bel cash?").
    """
    words = re.findall(r"[^\W_]+", text or "")
    folded = [_fold(w) for w in words]
    folded = [f[2:] if f.startswith("ال") and len(f) > 3 else f for f in folded]
    known = TYPE_WORDS["assurance"]
    for i, f in enumerate(folded):
        if f not in known:
            continue
        j = i + 1
        while j < len(words) and folded[j] in _BRIDGE:
            j += 1  # "assurance pour ma voiture", "ta2min 3la el karhba"
        around = [j]
        if f in ("insurance", "insurances"):
            around.insert(0, i - 1)
        for j in around:
            if 0 <= j < len(words) and len(folded[j]) >= 2 and not folded[j].isdigit() and folded[j] not in _NOT_AN_OBJECT \
                    and not any(folded[j] in ws for ws in TYPE_WORDS.values()) and not CASH_RE.search(folded[j]):
                return words[j]
    return None


def confirm_pending(slot: str) -> str:
    return "confirm_" + slot


def consume_answer(text: str, ex: Extraction, pending: Optional[str],
                   alternatives: Optional[list[float]] = None) -> bool:
    """Interpret a short answer ONLY against the question actually asked (Dalila discovery.consume_answer).

    When an amount question is pending and the whole message is an amount ("3000", "3 mille", "3 alef",
    "3000 dinar", "50 fel chhar"), that amount IS the answer: the question decides whether it is the total
    or the monthly figure, and an explicit "par mois" wins. Mutates `ex`; True when it consumed the message.
    """
    slot = _BARE_MEANS.get(pending or "")
    if slot is None:
        return False
    confirming = (pending or "").startswith("confirm_")
    bare = bare_amount(text)
    if bare is None:
        if confirming and alternatives and ex.affirm and not ex.has_amount:
            bare = (alternatives[0], None)  # "oui" / "ey" to "do you mean 2 000 DT or 2 000 000 DT?": the first reading
        else:
            return False
    value, period = bare
    if confirming:
        ex.needs_confirmation, ex.confirm_slot, ex.alternatives = False, None, []  # the visitor's pick is final
    ex.montant_total_dt = ex.montant_mensuel_dt = ex.periodicite_autre = None
    if period is None:
        setattr(ex, slot, value)
    elif period == "mois":
        ex.montant_mensuel_dt = value
    else:
        ex.periodicite_autre = period
    return True


def notion_categorie(notion: Notion) -> Optional[Categorie]:
    """Which product family a notion is about, read from its own keywords (no schema field needed)."""
    return detect_type(" ".join([notion.titre, *notion.mots_cles]))


# ------------------------------------------------------------------ intent

TurnKind = Literal["avantage", "besoin", "notion", "hors_sujet", "greet", "thanks", "wellbeing", "meta", "bye",
                   "ack", "inconnu"]


def classify_turn(text: str, ex: Extraction, *, pending: Optional[str], topic: Optional[Categorie],
                  notions: list[Notion]) -> TurnKind:
    """avantage first ("3lech", "pourquoi", "cash wala"...), then besoin, which beats notion when the message states a
    need (an amount, or a type with a need verb): "chnowa el kridi eli yalzemni?" is a request, not a definition."""
    if ex.avantage:
        return "avantage"
    if ex.explain and (ex.type or notions):
        return "notion"  # "nheb na3ref hajet 3ala les micro credits": to KNOW about it, even with an amount after
    if ex.has_amount or (ex.type and ex.need_verb):
        return "besoin"
    if pending and ex.has_slot:
        return "besoin"  # answering the question we asked (incl. a choice button)
    if notions and (ex.question_word or not ex.type):
        return "notion"  # "chnowa el kridi?" — a definition question
    if ex.has_slot:
        return "besoin"  # a bare "kridi" / "ta2min sa77a", or "j'ai 35 ans, artisane à Sfax"
    if ex.need_verb and topic:
        return "besoin"  # "n7eb wa7ed" right after the microcredit notion
    if pending and topic and ex.affirm:
        return "besoin"
    if ex.greeting and not strip_greeting(text).strip():
        return "greet"  # "salam aleikoum", "slm", "سلام عليكم": our own list, assistant/lang untouched
    c = courtesy(text)
    if c is not None:
        # "ahla bik", "labes", "y3aychek", "bislama", "ey" with nothing pending: our own tagged lists decide.
        return "ack" if c.kind == "yesno" else c.kind  # type: ignore[return-value]
    small = small_talk_classify(text)
    if small == "off_topic":
        return "hors_sujet"
    if small in ("greet", "thanks", "wellbeing", "meta"):
        return small  # type: ignore[return-value]
    return "inconnu"


# ------------------------------------------------------------------ slots and questions

def merge(need: Need, ex: Extraction, topic: Optional[Categorie] = None) -> Need:
    """Latest statement wins. A change of product family drops the family-specific slots."""
    data = need.model_dump()
    new_type = ex.type or (data["type"] or topic)
    if data["type"] and new_type != data["type"]:
        for k in ("montant_total_dt", "montant_mensuel_dt", "duree_mois", "sous_type"):
            data[k] = None
    data["type"] = new_type
    for k in ("montant_total_dt", "montant_mensuel_dt", "duree_mois", "sous_type", "profil", "region", "age", "cash"):
        v = getattr(ex, k)
        if v is not None:
            data[k] = v
    return Need(**data)


def missing(need: Need, *, periodicite_autre: Optional[str], questions_asked: int) -> Optional[Discriminator]:
    """The next question, or None when we can recommend. At most MAX_QUESTIONS before a recommendation;
    the type is the one slot we cannot recommend without."""
    if need.type is None:
        return "type"
    if questions_asked >= MAX_QUESTIONS:
        return None
    if periodicite_autre and need.montant_mensuel_dt is None:
        return "par_mois"
    if need.type == "credit" and need.montant_total_dt is None and need.montant_mensuel_dt is None:
        return "montant_credit"
    if need.type == "assurance" and need.montant_mensuel_dt is None and need.sous_type is None:
        return "assurance_quoi"
    if need.type == "epargne" and need.montant_mensuel_dt is None:
        return "montant_epargne"
    return None


# ------------------------------------------------------------------ relevance floor (user, live run)

_FAMILY_VOCAB = frozenset(w for lex in TYPE_WORDS.values() for w in lex)
_ARTICLES = frozenset("le la les l un une des d du de the a an".split())


def _family_keyword(kw: str) -> bool:
    """A keyword that only names a product family ("assurance", "ta2min", "kridi")."""
    return any(form and form <= _FAMILY_VOCAB for form in _keyword_forms(kw))


def is_family_notion(n: Notion) -> bool:
    """A notion whose subject IS a family: the head word of its title is a family word ("Le crédit",
    "Le portefeuille électronique"), unlike "La prime d'assurance" whose subject is the premium."""
    words = [w for w in re.findall(r"[^\W\d_]+", _fold(n.titre)) if w not in _ARTICLES]
    return bool(words) and words[0] in _FAMILY_VOCAB


def find_notions(text: str, show_fictitious: Optional[bool] = None) -> list[Notion]:
    """Notions that answer the message. A notion matched ONLY through a family word is not an answer, unless the
    notion is about that family itself: "ahkili 3ala les micro assurances" must not get the premium notion."""
    return [n for n, matched in notion_matches(text, show_fictitious=show_fictitious)
            if is_family_notion(n) or not all(_family_keyword(kw) for kw in matched)]


def family_notions(categorie: Optional[str], show_fictitious: Optional[bool] = None) -> list[Notion]:
    """The notions of one family, for the "here is what I can explain" buttons."""
    from assistant.knowledge.store import load_notions
    show = True if show_fictitious is None else show_fictitious
    return [n for n in load_notions() if n.type == "notion" and (show or not n.fictif)
            and notion_categorie(n) == categorie]


_SUBJECT_DROP = (_FILLER | _BRIDGE | QUESTION_WORDS) - _FAMILY_VOCAB | _lex("""ahkili a7kili ahkilna fasarli fasser fassarli fasserli
    na3ref n3ref chnowa chniya chnya chneya chnia ya3ni ma3neha a3tini ma3loumat hajet haja 7aja 7ajet 3ala 3la 3an
    tawa explique expliquez moi savoir parle parlez sur about tell me explain know is are what quoi c est qu ce que
    lfar9 far9 el far9 farq mabin mabinet binet bin difference entre between
    الفرق فرق بين احكيلي فسرلي فسر نعرف شنوة شنية يعني معناها على عن حاجة توا""")


def subject_of(text: str, max_words: int = 6) -> str:
    """What the visitor asked about, in their own words, to quote back ("micro assurances")."""
    words = [w for w in re.findall(r"[^\W_]+", text or "") if _fold(w) not in _SUBJECT_DROP]
    return " ".join(words[:max_words])
