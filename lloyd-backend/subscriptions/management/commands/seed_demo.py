"""Profils de demonstration (donnees fictives) pour presenter la plateforme sans saisie.

Les numeros commencent par 1 (+216 1x xxx xxx) : aucun numero tunisien
d'abonne ne commence ainsi. Commande idempotente.
Usage : python manage.py seed_demo
"""
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from accounts.models import ClientProfile
from matching.engine import Request, recommend
from claims.models import DemoClaim
from offers.models import Agency, Product
from subscriptions.models import ContactRequest

PROFILES = [
    {"phone": "+21610000001", "full_name": "Salah Démo (fictif)", "region": "Kairouan", "activity": "agriculteur (oliviers)",
     "income_frequency": "seasonal", "monthly_income": None, "category": "agricultural"},
    {"phone": "+21610000002", "full_name": "Amel Démo (fictive)", "region": "Sfax", "activity": "couturière à domicile",
     "income_frequency": "irregular", "monthly_income": "600", "category": "health"},
    {"phone": "+21610000003", "full_name": "Karim Démo (fictif)", "region": "Sousse", "activity": "chauffeur de taxi",
     "income_frequency": "weekly", "monthly_income": "1200", "category": "vehicle"},
]


class Command(BaseCommand):
    help = "Crée 3 profils clients fictifs, leurs demandes de contact et un parcours démo complet (contrat, sinistre, notifications)."

    @transaction.atomic
    def handle(self, *args, **options):
        if not Product.objects.exists():
            raise CommandError("Catalogue vide : lancez d'abord python manage.py seed_catalogue.")
        for i, data in enumerate(PROFILES):
            data = dict(data)
            category = data.pop("category")
            client, _ = ClientProfile.objects.update_or_create(phone=data["phone"], defaults={**data, "consent_given": True})
            if client.contact_requests.exists():
                continue
            # Le produit est choisi par le moteur de recommandation lui-meme.
            result = recommend(Request(governorate=client.region, activity=client.activity,
                                       income_frequency=client.income_frequency, category=category, limit=1))
            if not result["recommendations"]:
                continue
            product = result["recommendations"][0].product
            agency = Agency.objects.filter(company=product.company, governorate=client.region).order_by("name").first()
            req = ContactRequest.objects.create(client=client, product=product, agency=agency, preferred_time="matin",
                                                message="Demande créée pour la démonstration.", consent_given=True)
            if i == 2:  # parcours complet pour le 3e profil
                req.status = ContactRequest.Status.CONTACTED
                req.save()
                req.status = ContactRequest.Status.ACCEPTED
                req.save()
                claim = DemoClaim.objects.create(contract=req.contract, claim_type="Accident de la circulation",
                                                 incident_date=timezone.localdate(),
                                                 description="Choc arrière à un feu rouge, constat amiable rempli (démonstration).")
                claim.status = DemoClaim.Status.DOCUMENTS_REQUIRED
                claim.save()
            self.stdout.write(f"{client.full_name} ({client.phone}) : {product.name} — {product.company.name}")
        self.stdout.write(self.style.SUCCESS("Profils de démonstration prêts. Espace client : téléphones 10000001, 10000002, 10000003."))
