"""Charge le catalogue (data/catalogue_offres.json) dans la base.

Idempotent : relancer la commande met a jour les fiches existantes (cle : "id"
du JSON) et recree leurs regles d'eligibilite, sans doublons.
"""
import json
import re
from datetime import date
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.text import slugify

from offers.models import EligibilityRule, Offer, Provider

DEFAULT_FILE = Path(settings.BASE_DIR).parent / "data" / "catalogue_offres.json"

OFFER_TYPES = {"credit": Offer.OfferType.CREDIT, "assurance": Offer.OfferType.INSURANCE, "epargne": Offer.OfferType.SAVINGS}
STATUSES = {"actif": Offer.Status.ACTIVE, "a verifier": Offer.Status.TO_VERIFY, "probablement clos": Offer.Status.PROBABLY_CLOSED}
SOURCE_TYPES = {"officielle": Offer.SourceType.OFFICIAL, "presse": Offer.SourceType.PRESS}

# Type d'institution, deduit du nom (premier mot-cle trouve).
PROVIDER_KINDS = [
    ("assurance", Provider.Kind.INSURER),
    ("bank", Provider.Kind.BANK),
    ("banque", Provider.Kind.BANK),
    ("enda", Provider.Kind.MICROFINANCE),
    ("microcred", Provider.Kind.MICROFINANCE),
    ("advans", Provider.Kind.MICROFINANCE),
    ("tamkeen", Provider.Kind.MICROFINANCE),
    ("taysir", Provider.Kind.MICROFINANCE),
]

R = EligibilityRule.Criterion
OP = EligibilityRule.Operator


def provider_kind(name):
    lowered = name.lower()
    for keyword, kind in PROVIDER_KINDS:
        if keyword in lowered:
            return kind
    return Provider.Kind.OTHER


def rules_from_condition(text):
    """Traduit une condition en texte libre en regles structurees.

    Seules les formulations reconnues sans ambiguite deviennent des regles ;
    toutes les conditions restent de toute facon dans Offer.conditions.
    """
    t = text.lower()
    rules = []

    m = re.search(r"(\d{2})\s*a\s*(\d{2})\s*ans", t)
    if m:
        lo, hi = int(m.group(1)), int(m.group(2))
        rules.append((R.AGE, OP.BETWEEN, [lo, hi], f"Avoir entre {lo} et {hi} ans"))
    m = re.search(r"(\d{2})\s*ans\s*ou\s*moins", t)
    if m:
        hi = int(m.group(1))
        rules.append((R.AGE, OP.LTE, hi, f"Avoir {hi} ans ou moins"))

    if "nationalite tunisienne" in t:
        rules.append((R.RESIDENCY, OP.EQ, True, "Être de nationalité tunisienne ou avoir une carte de séjour valide"))

    if re.search(r"\bclient\b", t) and ("etre client" in t or "credit en cours" in t):
        rules.append((R.EXISTING_CLIENT, OP.EQ, True, "Être déjà client de l'institution"))

    if "situation de handicap" in t:
        rules.append((R.DISABILITY, OP.EQ, True, "Être en situation de handicap"))

    return rules


def to_decimal(value):
    return None if value is None else Decimal(str(value))


def to_date(value):
    return None if not value else date.fromisoformat(value)


class Command(BaseCommand):
    help = "Charge data/catalogue_offres.json : institutions, offres et regles d'eligibilite."

    def add_arguments(self, parser):
        parser.add_argument("--file", type=Path, default=DEFAULT_FILE, help="Chemin du JSON du catalogue.")

    def handle(self, *args, **options):
        path = options["file"]
        if not path.exists():
            raise CommandError(f"Fichier introuvable : {path}")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            items = data["offres"]
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            raise CommandError(f"JSON invalide ({exc}). Attendu : un objet avec une liste 'offres'.") from exc

        with transaction.atomic():
            counts = self.load(items)

        self.stdout.write(self.style.SUCCESS(
            f"{counts['offers']} offres ({counts['created']} creees, {counts['offers'] - counts['created']} mises a jour), "
            f"{counts['providers']} institutions, {counts['rules']} regles."
        ))

    def load(self, items):
        created_count = rule_count = 0
        providers = set()
        for item in items:
            try:
                offer_type = OFFER_TYPES[item["type"]]
                status = STATUSES[item["statut"]]
                source_type = SOURCE_TYPES[item["source_type"]]
            except KeyError as exc:
                raise CommandError(f"Fiche {item.get('id')} : valeur inconnue {exc}") from exc

            provider = self.get_provider(item["institution"], item["source_url"], source_type)
            providers.add(provider.pk)

            offer, created = Offer.objects.update_or_create(
                slug=item["id"],
                defaults={
                    "provider": provider,
                    "name": item["produit"],
                    "offer_type": offer_type,
                    "description": item.get("description") or "",
                    "amount_min": to_decimal(item.get("montant_min_dt")),
                    "amount_max": to_decimal(item.get("montant_max_dt")),
                    "max_duration_months": item.get("duree_max_mois"),
                    "grace_period": item.get("grace") or "",
                    "cost": item.get("cout") or "",
                    "coverage": item.get("couverture") or "",
                    "target_audiences": item.get("public") or [],
                    "conditions": item.get("conditions") or [],
                    "required_documents": item.get("documents") or [],
                    "processing_time": item.get("delai_traitement") or "",
                    "source_url": item["source_url"],
                    "source_type": source_type,
                    "info_date": to_date(item.get("date_info")),
                    "checked_on": to_date(item["date_consultation"]),
                    "status": status,
                    "notes": item.get("notes") or "",
                },
            )
            created_count += created

            offer.rules.all().delete()
            for condition in offer.conditions:
                for criterion, operator, value, label in rules_from_condition(condition):
                    EligibilityRule.objects.create(
                        offer=offer, criterion=criterion, operator=operator, value=value, label=label
                    )
                    rule_count += 1

        return {"offers": len(items), "created": created_count, "providers": len(providers), "rules": rule_count}

    def get_provider(self, name, source_url, source_type):
        provider, created = Provider.objects.get_or_create(
            name=name,
            defaults={"slug": slugify(name)[:150], "kind": provider_kind(name)},
        )
        # Site web : seulement depuis une source officielle, jamais devine.
        if not provider.website and source_type == Offer.SourceType.OFFICIAL:
            parts = urlsplit(source_url)
            provider.website = f"{parts.scheme}://{parts.netloc}"
            provider.save(update_fields=["website"])
        return provider
