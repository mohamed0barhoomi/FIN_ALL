"""Moteur de recommandation d'assurance : regles explicables, sans apprentissage.

Etape 1, exclusion (avec la raison) :
  - categorie demandee differente ;
  - cible declaree explicitement incompatible (ex. produit reserve aux entreprises pour un particulier) ;
  - age hors de la tranche publiee dans les conditions d'eligibilite.
Une information manquante n'exclut jamais : elle part dans "a verifier".

Etape 2, score (voir SCORING_TABLE) : chaque point est justifie par une phrase en francais.
A score egal : contrats individuels avant contrats de groupe, puis plus d'agences locales, puis nom.
"""
import re
import unicodedata
from dataclasses import dataclass, field

from django.db.models import Count

from offers.models import Agency, Category, Company, Product, Segment

CATEGORY_LABELS = dict(Category.choices)
SEGMENT_LABELS = dict(Segment.choices)

SCORING_TABLE = [
    {"criterion": "category", "points": 3, "when": "Le produit est de la catégorie d'assurance demandée.",
     "reason": "Type d'assurance demandé : <catégorie>"},
    {"criterion": "segment", "points": 2, "when": "Le produit vise la cible du client (déclarée ou déduite de son activité).",
     "reason": "Offre destinée aux : <cible> [(déduit de votre activité)]"},
    {"criterion": "open_to_individuals", "points": 1,
     "when": "Client professionnel ou agriculteur et produit ouvert aux particuliers (couverture personnelle).",
     "reason": "Offre ouverte aux particuliers : couverture personnelle"},
    {"criterion": "local_agency", "points": 2, "when": "La compagnie a au moins une agence référencée dans le gouvernorat du client.",
     "reason": "<n> agence(s) <compagnie> dans votre gouvernorat (<gouvernorat>)"},
    {"criterion": "microinsurance", "points": 2, "when": "Produit de micro-assurance et revenus irréguliers ou saisonniers.",
     "reason": "Micro-assurance adaptée aux revenus irréguliers"},
    {"criterion": "age", "points": 1, "when": "L'âge du client est dans la tranche publiée par la compagnie.",
     "reason": "Âge compatible avec la condition publiée"},
    {"criterion": "coverages_published", "points": 1, "when": "Les garanties ou les formules sont publiées.",
     "reason": "Garanties détaillées publiées par la compagnie"},
    {"criterion": "documents_published", "points": 1, "when": "Les pièces à fournir sont publiées.",
     "reason": "Pièces à fournir publiées"},
    {"criterion": "claims_published", "points": 1, "when": "La procédure de déclaration de sinistre est publiée.",
     "reason": "Procédure de sinistre publiée"},
]
POINTS = {row["criterion"]: row["points"] for row in SCORING_TABLE}

ACTIVITY_KEYWORDS = [
    (Segment.AGRICULTEURS, ("agricult", "fellah", "eleveur", "elevage", "pecheur", "peche", "olivier", "ferme", "maraich", "apicult")),
    (Segment.PROFESSIONNELS, ("commercant", "commerce", "artisan", "vendeur", "epicier", "boutique", "coiffeu", "menuisier",
                              "plombier", "electricien", "mecanicien", "chauffeur", "taxi", "louage", "couturi", "boulang",
                              "patissier", "restaurat", "cafe", "medecin", "avocat", "pharmacien", "liberal", "freelance",
                              "independant", "auto-entrepreneur", "transporteur", "macon", "forgeron", "tisserand")),
    (Segment.ENTREPRISES, ("entreprise", "societe", "pme", "sarl", "usine")),
    (Segment.PARTICULIERS, ("salarie", "employe", "fonctionnaire", "etudiant", "retraite", "sans emploi", "chomeur",
                            "femme au foyer", "menagere", "ouvrier", "enseignant")),
]

GROUP_WORDS = re.compile(r"\b(groupe|collective?|salaries|personnel)\b")

MISSING_TO_FRENCH = {
    "pricing": "Tarif non publié : demandez un devis à l'agence.",
    "exclusions": "Exclusions non publiées : demandez les conditions générales.",
    "claims": "Procédure de sinistre non publiée : renseignez-vous à l'agence.",
    "eligibility": "Conditions d'éligibilité non publiées.",
    "description": None,
}


def plain(text):
    return "".join(c for c in unicodedata.normalize("NFD", text or "") if unicodedata.category(c) != "Mn").lower()


def segment_from_activity(activity):
    text = plain(activity)
    if not text:
        return None
    for code, words in ACTIVITY_KEYWORDS:
        if any(w in text for w in words):
            return code.value
    return None


AGE_PATTERNS = [
    (re.compile(r"(?:entre|de)\s+(\d{1,2})\s*(?:ans)?\s*(?:et|a)\s+(\d{1,2})\s*ans"), "range"),
    (re.compile(r"(?:moins de|jusqu'?\s*a|au plus|maximum|max\.?|n'excede pas|ne depasse pas)\s*(\d{1,2})\s*ans"), "max"),
    (re.compile(r"(?:plus de|au moins|minimum|min\.?|a partir de|des)\s*(\d{1,2})\s*ans"), "min"),
]


def age_bounds(eligibility):
    """(min, max) lus dans le texte d'eligibilite, ou None si aucune tranche d'age n'est publiee."""
    text = plain(eligibility)
    if not text:
        return None
    for pattern, kind in AGE_PATTERNS:
        m = pattern.search(text)
        if m:
            if kind == "range":
                lo, hi = int(m.group(1)), int(m.group(2))
                return (min(lo, hi), max(lo, hi))
            if kind == "max":
                return (None, int(m.group(1)))
            return (int(m.group(1)), None)
    return None


@dataclass
class Request:
    governorate: str | None = None
    activity: str | None = None
    income_frequency: str | None = None
    monthly_income: float | None = None
    category: str | None = None
    segment: str | None = None
    age: int | None = None
    need: str | None = None
    microinsurance: bool = False  # True : micro-assurance uniquement
    limit: int = 5


@dataclass
class Evaluation:
    product: Product
    score: int = 0
    breakdown: list = field(default_factory=list)
    reasons: list = field(default_factory=list)
    to_verify: list = field(default_factory=list)
    excluded: str | None = None
    local_agencies: int = 0
    is_group: bool = False

    def add(self, criterion, reason):
        points = POINTS[criterion]
        self.score += points
        self.breakdown.append({"criterion": criterion, "points": points})
        self.reasons.append(reason)


def normalize_governorate(value):
    from offers.models import GOVERNORATES

    if not value:
        return None
    target = plain(value).strip()
    for g in GOVERNORATES:
        if plain(g) == target:
            return g
    return value.strip()


def evaluate(product, req, client_segment, segment_derived, agencies_by_company, governorate):
    ev = Evaluation(product=product)
    product_segments = product.segments or []

    # Exclusions
    if req.microinsurance and not product.is_microinsurance:
        ev.excluded = "Pas une micro-assurance (filtre micro-assurance uniquement)"
        return ev
    if req.category and product.category != req.category:
        ev.excluded = f"Catégorie {CATEGORY_LABELS.get(product.category, product.category)}, vous cherchez : {CATEGORY_LABELS.get(req.category, req.category)}"
        return ev
    if client_segment and not segment_derived and product_segments and client_segment not in product_segments:
        if client_segment != Segment.PARTICULIERS and Segment.PARTICULIERS in product_segments:
            pass  # un professionnel peut aussi souscrire une offre ouverte aux particuliers
        else:
            labels = ", ".join(SEGMENT_LABELS.get(s, s) for s in product_segments)
            ev.excluded = f"Offre destinée aux : {labels} ; vous êtes : {SEGMENT_LABELS.get(client_segment, client_segment)}"
            return ev
    bounds = age_bounds(product.eligibility)
    if req.age is not None and bounds:
        lo, hi = bounds
        if (lo is not None and req.age < lo) or (hi is not None and req.age > hi):
            span = f"entre {lo} et {hi} ans" if lo is not None and hi is not None else (f"au plus {hi} ans" if hi is not None else f"au moins {lo} ans")
            ev.excluded = f"Âge {req.age} ans : la condition publiée demande {span}"
            return ev

    # Score
    if req.category:
        ev.add("category", f"Type d'assurance demandé : {CATEGORY_LABELS.get(req.category, req.category)}")
    if client_segment and client_segment in product_segments:
        label = SEGMENT_LABELS.get(client_segment, client_segment).lower()
        ev.add("segment", f"Offre destinée aux : {label}" + (" (déduit de votre activité)" if segment_derived else ""))
    elif not product_segments:
        ev.to_verify.append("Cible du produit non publiée.")
    if (client_segment in (Segment.PROFESSIONNELS, Segment.AGRICULTEURS)
            and client_segment not in product_segments and Segment.PARTICULIERS in product_segments):
        ev.add("open_to_individuals", "Offre ouverte aux particuliers : couverture personnelle")
    if GROUP_WORDS.search(plain(product.name)):
        ev.is_group = True
        ev.to_verify.append("Contrat de groupe : il couvre plusieurs personnes (salariés, membres), pas un seul assuré.")
    if governorate:
        n = agencies_by_company.get(product.company_id, 0)
        ev.local_agencies = n
        if n:
            ev.add("local_agency", f"{n} agence{'s' if n > 1 else ''} {product.company.name} dans votre gouvernorat ({governorate})")
        else:
            ev.to_verify.append(f"Aucune agence {product.company.name} référencée dans votre gouvernorat : consultez la carte des agences.")
    else:
        ev.to_verify.append("Gouvernorat non indiqué : impossible de vérifier la présence d'une agence proche.")
    if product.is_microinsurance and req.income_frequency in ("irregular", "seasonal"):
        ev.add("microinsurance", "Micro-assurance adaptée aux revenus irréguliers")
    if bounds:
        if req.age is None:
            ev.to_verify.append(f"Condition d'âge publiée : {product.eligibility}")
        else:
            ev.add("age", "Âge compatible avec la condition publiée")
    elif product.eligibility:
        ev.to_verify.append(f"Condition publiée : {product.eligibility}")
    if product.coverages or product.variant_count:
        ev.add("coverages_published", "Garanties détaillées publiées par la compagnie")
    if product.subscription_documents:
        ev.add("documents_published", "Pièces à fournir publiées")
    if product.claims:
        ev.add("claims_published", "Procédure de sinistre publiée")
    for f in product.missing_fields or []:
        text = MISSING_TO_FRENCH.get(f)
        if text:
            ev.to_verify.append(text)
    if req.income_frequency in ("irregular", "seasonal") and not product.is_microinsurance:
        ev.to_verify.append("Revenus irréguliers : demandez si la prime peut être payée en plusieurs fois.")
    return ev


def recommend(req: Request):
    client_segment, derived = None, False
    if req.segment:
        client_segment = req.segment
    else:
        client_segment = segment_from_activity(req.activity)
        derived = client_segment is not None
    governorate = normalize_governorate(req.governorate)

    agencies_by_company = {}
    if governorate:
        rows = Agency.objects.filter(governorate=governorate).values("company_id").annotate(n=Count("id"))
        agencies_by_company = {r["company_id"]: r["n"] for r in rows}

    products = (Product.objects.select_related("company")
                .filter(company__products_status=Company.ProductsStatus.LISTED)
                .annotate(variant_count=Count("variants")))
    kept, excluded = [], {}
    for product in products:
        ev = evaluate(product, req, client_segment, derived, agencies_by_company, governorate)
        if ev.excluded:
            excluded[ev.excluded] = excluded.get(ev.excluded, 0) + 1
        else:
            kept.append(ev)
    kept.sort(key=lambda e: (-e.score, e.is_group, -e.local_agencies, e.product.name, e.product.code))
    return {
        "client": {
            "segment": client_segment,
            "segment_label": SEGMENT_LABELS.get(client_segment) if client_segment else None,
            "segment_derived_from_activity": derived,
            "governorate": governorate,
            "category": req.category,
            "need": req.need,
        },
        "recommendations": kept[: req.limit],
        "eligible_count": len(kept),
        "excluded_count": sum(excluded.values()),
        "excluded_reasons": [{"reason": r, "count": n} for r, n in sorted(excluded.items(), key=lambda x: -x[1])],
    }
