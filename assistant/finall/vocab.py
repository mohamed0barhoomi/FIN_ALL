"""Words -> the platform's codes. Never a code the platform does not have (reference values of the contract).

Every lexicon is matched on folded text (accents dropped, lower case), whole words only. Arabic, Arabizi, French
and English forms. A word we do not know maps to nothing: the caller asks, it never guesses a code.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Literal, Optional

InsuranceCategory = Literal["vehicle", "property", "health", "life", "accident", "agricultural", "credit-life", "other"]
IncomeFrequency = Literal["weekly", "monthly", "seasonal", "irregular"]

CATEGORY_CODES: tuple[str, ...] = ("vehicle", "property", "health", "life", "accident", "agricultural", "credit-life",
                                   "other")
INCOME_CODES: tuple[str, ...] = ("weekly", "monthly", "seasonal", "irregular")

# The 24 governorates, exact spelling of the contract (reference values). Input tolerates accents, case and the
# Arabic / Arabizi names below.
GOVERNORATES: dict[str, tuple[str, ...]] = {
    "Ariana": ("ariana", "aryana", "أريانة", "اريانة"),
    "Béja": ("beja", "bja", "باجة"),
    "Ben Arous": ("ben arous", "ben 3rous", "bin arous", "بن عروس"),
    "Bizerte": ("bizerte", "benzart", "binzart", "بنزرت"),
    "Gabès": ("gabes", "gabis", "9abes", "قابس"),
    "Gafsa": ("gafsa", "9afsa", "قفصة"),
    "Jendouba": ("jendouba", "jandouba", "جندوبة"),
    # "Kérouan": Whisper's French spelling (measured)
    "Kairouan": ("kairouan", "kairouen", "kerouan", "kairwan", "9ayrawen", "9airawen", "l9ayrawen", "qairawan", "القيروان", "قيروان"),
    "Kasserine": ("kasserine", "9asrine", "kasrine", "القصرين", "قصرين"),
    "Kébili": ("kebili", "9bili", "قبلي"),
    "Le Kef": ("le kef", "el kef", "kef", "lkef", "الكاف", "كاف"),
    "La Manouba": ("la manouba", "manouba", "mannouba", "منوبة"),
    "Mahdia": ("mahdia", "mehdia", "المهدية", "مهدية"),
    "Médenine": ("medenine", "mednine", "مدنين"),
    "Monastir": ("monastir", "mestir", "المنستير", "منستير"),
    "Nabeul": ("nabeul", "nabel", "نابل"),
    "Sfax": ("sfax", "sfa9es", "صفاقس"),
    "Sidi Bouzid": ("sidi bouzid", "sidi bouzaiene", "سيدي بوزيد"),
    "Siliana": ("siliana", "سليانة"),
    "Sousse": ("sousse", "sousa", "soussa", "soos", "سوسة", "سوسه"),  # "Soos": Whisper's English spelling (measured)
    "Tataouine": ("tataouine", "tatawin", "تطاوين"),
    "Tozeur": ("tozeur", "touzer", "توزر"),
    "Tunis": ("tunis", "tounes", "تونس العاصمة", "تونس"),
    "Zaghouan": ("zaghouan", "zaghwen", "زغوان"),
}

CATEGORY_WORDS: dict[str, tuple[str, ...]] = {
    "health": ("sante", "health", "maladie", "malade", "medical", "medicale", "medecin", "soins", "hospitalisation",
               "hopital", "clinique", "sa77a", "sa7a", "sahha", "tbib", "mardh", "spitar", "sbitar", "mridh", "dwe",
               "صحة", "صحه", "مرض", "طبيب", "سبيطار", "مستشفى", "علاج", "دوا",
               "صحي", "صحيا", "صحية", "صحيه"),  # MSA "تأمينا صحيا" (measured, Standard Arabic voice)
    "vehicle": ("voiture", "auto", "automobile", "vehicule", "vehicules", "moto", "camion", "taxi", "louage", "karhba",
                "karahba", "kar7ba", "car insurance", "my car", "vehicle", "vehicles", "truck", "motorbike", "scooter", "كرهبة", "كرهبه", "سيارة", "موتور", "لواج",
                "فوتور", "فواتور", "كرهبتي"),  # "voiture" said inside Derja, as Whisper writes it (measured)
    "property": ("maison", "habitation", "logement", "appartement", "incendie", "magasin", "boutique", "dar", "7anout",
                 "home", "house", "fire", "shop", "منزل", "دار", "داري", "حانوت", "حريق", "الحريق", "مسكن"),
    "life": ("vie", "deces", "prevoyance", "retraite", "obseques", "life", "death", "funeral", "7ayet", "mout",
             "حياة", "وفاة", "موت", "تقاعد"),
    "accident": ("accident", "accidents", "blessure", "ksida", "injury", "حادث", "حوادث"),
    "agricultural": ("agricole", "agriculture", "recolte", "recoltes", "betail", "troupeau", "cheptel", "ferme",
                     "fla7a", "falaha", "sabba", "saba", "ghnem", "bagra", "crop", "crops", "harvest", "livestock",
                     "farm", "farming", "صابة", "غنم", "بقر", "محصول", "ماشية", "فلاحي", "فلاحية"),
    "other": ("autre", "autres", "other", "okhra", "ekher", "آخر", "أخرى", "اخرى"),
}
# The platform's own French labels (reference values), read back from its excluded_reasons sentences.
CATEGORY_FR_LABELS: dict[str, str] = {
    "Automobile et véhicules": "vehicle", "Habitation et biens": "property", "Santé": "health",
    "Vie, épargne et prévoyance": "life", "Accidents et protection": "accident", "Agricole": "agricultural",
    "Assurance liée à un prêt": "credit-life", "Autres assurances": "other",
}
# "Insurance for a loan": an insurance word AND a loan word in the same message.
LOAN_WORDS = ("credit", "pret", "emprunt", "emprunteur", "loan", "kridi", "kredi", "9ardh", "قرض", "كريدي")
# The visitor has (or is taking) a loan: the precondition of any credit-life product (user, stage 2). A loan word,
# or an existing repayment.
REPAYMENT_WORDS = ("microcredit", "micro credit", "credits", "prets", "loans", "remboursement", "rembourse",
                   "rembourser", "echeance", "echeances", "traite", "traites", "mensualite", "mensualites",
                   "repayment", "repayments", "repay", "instalment", "installment", "a9sat", "9ist", "9sat", "kridiyet",
                   "قروض", "أقساط", "اقساط", "قسط", "كريديات")

# What the visitor does -> a short French activity the platform's engine reads ("agricultrice" -> agriculteurs).
ACTIVITY_WORDS: dict[str, tuple[str, ...]] = {
    "agricultrice": ("agricultrice", "fella7a", "fellaha", "fla7a mra", "فلاحة"),
    "agriculteur": ("agriculteur", "paysan", "farmer", "fella7", "fellah", "fla7", "فلاح"),
    "éleveur": ("eleveur", "eleveuse", "mrabbi", "breeder", "herder", "مربي"),
    "artisane": ("artisane", "7rayfiya", "7arfiya", "حرفية"),
    "artisan": ("artisan", "craftsman", "7rayfi", "7arfi", "7erfi", "حرفي"),
    "commerçante": ("commercante", "tajra", "تاجرة"),
    "commerçant": ("commercant", "shopkeeper", "trader", "tajer", "tejer", "تاجر"),
    "pêcheur": ("pecheur", "fisherman", "ba77ar", "bahhar", "بحار"),
    "chauffeur": ("chauffeur", "driver", "sayeg", "sayyeg", "سواق", "سايق"),
    "salarié": ("salarie", "salariee", "employe", "employee", "fonctionnaire", "mouwadhaf", "mwadhef", "khaddem",
                "موظف", "خدام"),
    "étudiant": ("etudiant", "etudiante", "student", "talib", "taliba", "طالب", "طالبة"),
    "femme au foyer": ("femme au foyer", "housewife", "fi dar", "ربة بيت"),
    "sans emploi": ("chomeur", "chomeuse", "sans emploi", "unemployed", "ma nekhdemch", "battal", "بطال", "ما نخدمش"),
}

# Income frequency. "Strong" words name it anywhere in a sentence; the others only count when the visitor answers
# the income question, or next to an income word ("salaire", "dakhli", "income"): "12 dinar fel chhar" is an amount.
INCOME_STRONG: dict[str, tuple[str, ...]] = {
    "seasonal": ("saison", "saisonnier", "saisonniere", "saisonniers", "saisonnieres", "mousem", "mawsem",
                 "bel mousem", "seasonal", "by season", "موسم", "موسمي", "بالموسم"),
    "irregular": ("irregulier", "irreguliere", "irreguliers", "irregulieres", "variable", "variables", "ca depend",
                  "pas fixe", "mouch 9ar", "mouch 9ara", "mich 9ar", "mouch fixe", "mara mara", "irregular", "it varies", "varies", "موش قارة",
                  "it depends", "موش قار", "مش قار", "مرة مرة", "ماهوش قار"),
    "monthly": ("chahriya", "chehriya", "salaire mensuel", "monthly salary", "شهرية"),
}
INCOME_IN_CONTEXT: dict[str, tuple[str, ...]] = {
    "weekly": ("semaine", "chaque semaine", "hebdo", "hebdomadaire", "jem3a", "kol jem3a", "bel jem3a", "weekly",
               "every week", "week", "أسبوع", "جمعة", "كل جمعة"),
    "monthly": ("mois", "chaque mois", "mensuel", "mensuelle", "chhar", "kol chhar", "bel chhar", "monthly",
                "every month", "month", "salaire", "salary", "شهر", "كل شهر"),
    "seasonal": ("recolte", "harvest", "sabba", "صابة"),
    "irregular": ("depend", "ca varie", "kif kif", "ki tji", "حسب"),
}
INCOME_CUES = ("salaire", "revenu", "revenus", "paye", "payee", "dakhli", "dakhel", "nkhallsouni", "flousi",
               "income", "paid", "salary", "دخلي", "دخل", "خلاصي")


def fold(text: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFKD", (text or "").casefold())
                   if not unicodedata.combining(c)).strip()


def _rx(words) -> re.Pattern:
    alts = sorted({re.escape(fold(w)) for w in words}, key=len, reverse=True)
    return re.compile(r"(?<!\w)(?:" + "|".join(alts) + r")(?!\w)")


def _strip_article(folded: str) -> str:
    """"الصحة" -> "صحة", "l9ayrawen" stays: only the Arabic article, on words of 4+ letters."""
    # Also the article glued to a preposition or "and": "للكرهبة" (for the car), "بالكرهبة", "والدار", "فالصحة".
    folded = re.sub(r"(?<!\w)(?:لل|بال|وال|فال|كال)(?=\w{3})", "", folded)
    return re.sub(r"(?<!\w)ال(?=\w{3})", "", folded)


_GOV_RX = [(name, _rx(names + (name,))) for name, names in GOVERNORATES.items()]
_CAT_RX = {code: _rx(words) for code, words in CATEGORY_WORDS.items()}
_LOAN_RX = _rx(LOAN_WORDS)
_LOAN_MENTION_RX = _rx(LOAN_WORDS + REPAYMENT_WORDS)
_INSURANCE_RX = _rx(("assurance", "assurances", "insurance", "ta2min", "t2amin", "taamin", "tamin", "تأمين", "تامين"))
_ACT_RX = [(act, _rx(words)) for act, words in ACTIVITY_WORDS.items()]
_INC_STRONG_RX = {k: _rx(v) for k, v in INCOME_STRONG.items()}
_INC_CTX_RX = {k: _rx(v + INCOME_STRONG.get(k, ())) for k, v in INCOME_IN_CONTEXT.items()}
_INC_CUE_RX = _rx(INCOME_CUES)


def _text(text: str) -> str:
    f = fold(text)
    return f + " " + _strip_article(f)


def governorate(text: str) -> Optional[str]:
    """The exact spelling of a governorate named in the text, or None."""
    t = _text(text)
    for name, rx in _GOV_RX:
        if rx.search(t):
            return name
    return None


def category(text: str) -> Optional[str]:
    """One of the 8 codes, or None. A loan word next to an insurance word is credit-life ("ta2min 3al kridi")
    unless another category is named ("j'ai un crédit, je cherche une assurance santé" -> health); a loan word
    without an insurance word is a loan request (out of the platform's scope), never an insurance category."""
    t = _text(text)
    named = next((code for code, rx in _CAT_RX.items() if rx.search(t)), None)
    if _LOAN_RX.search(t):
        if not _INSURANCE_RX.search(t):
            return None  # "crédit agricole", "kridi fel fla7a": what the LOAN is for, not something to insure
        # "ta2min 3al kridi" -> credit-life; "3andi kridi, n7eb ta2min sa77a" -> health (the loan is context)
        return named or "credit-life"
    return named


def mentions_loan(text: str) -> bool:
    """A loan, a credit or a repayment named anywhere in the message: "3andi kridi", "je rembourse un prêt"."""
    return bool(_LOAN_MENTION_RX.search(_text(text)))


def activity(text: str) -> Optional[str]:
    t = _text(text)
    for act, rx in _ACT_RX:
        if rx.search(t):
            return act
    return None


def income_frequency(text: str, *, answering: bool = False) -> Optional[str]:
    """weekly | monthly | seasonal | irregular. Outside an answer to the income question, only unambiguous words
    count, or a period next to an income word ("dakhli kol chhar", "salaire mensuel")."""
    t = _text(text)
    for code, rx in _INC_STRONG_RX.items():
        if rx.search(t):
            return code
    if answering or _INC_CUE_RX.search(t):
        for code, rx in _INC_CTX_RX.items():
            if rx.search(t):
                return code
    return None
