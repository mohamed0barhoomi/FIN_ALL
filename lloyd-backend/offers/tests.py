import json
from datetime import date
from decimal import Decimal
from io import StringIO

from django.core.management import CommandError, call_command
from django.db import IntegrityError, transaction
from django.test import TestCase

from .management.commands.seed_catalogue import DEFAULT_FILE, rules_from_condition
from .models import EligibilityRule, Offer, Provider


def seed():
    call_command("seed_catalogue", stdout=StringIO())


class ModelTests(TestCase):
    def setUp(self):
        self.provider = Provider.objects.create(name="Enda Tamweel", slug="enda-tamweel")

    def make_offer(self, **kwargs):
        fields = {
            "slug": "test-offre",
            "provider": self.provider,
            "name": "Offre test",
            "offer_type": Offer.OfferType.CREDIT,
            "source_url": "https://www.endatamweel.tn/",
            "source_type": Offer.SourceType.OFFICIAL,
            "checked_on": date(2026, 12, 4),
        }
        fields.update(kwargs)
        return Offer.objects.create(**fields)

    def test_offer_slug_is_unique(self):
        self.make_offer()
        with transaction.atomic(), self.assertRaises(IntegrityError):
            self.make_offer()

    def test_amount_min_cannot_exceed_max(self):
        with transaction.atomic(), self.assertRaises(IntegrityError):
            self.make_offer(amount_min=Decimal("5000"), amount_max=Decimal("500"))

    def test_provider_with_offers_cannot_be_deleted(self):
        from django.db.models import ProtectedError

        self.make_offer()
        with self.assertRaises(ProtectedError):
            self.provider.delete()

    def test_rules_are_deleted_with_their_offer(self):
        offer = self.make_offer()
        EligibilityRule.objects.create(offer=offer, criterion="age", operator="between", value=[18, 65], label="18 a 65 ans")
        offer.delete()
        self.assertEqual(EligibilityRule.objects.count(), 0)


class ConditionParsingTests(TestCase):
    def test_age_range(self):
        self.assertEqual(rules_from_condition("18 a 65 ans"), [("age", "between", [18, 65], "Avoir entre 18 et 65 ans")])

    def test_age_maximum(self):
        self.assertEqual(rules_from_condition("64 ans ou moins")[0][:3], ("age", "lte", 64))

    def test_existing_client(self):
        for text in ("Etre client d'Enda Tamweel", "Etre client micro-entrepreneur d'Enda", "Client avec un credit en cours"):
            self.assertEqual(rules_from_condition(text)[0][:3], ("existing_client", "eq", True), text)

    def test_free_text_gives_no_rule(self):
        self.assertEqual(rules_from_condition("Octroi au cas par cas selon le profil et l'historique"), [])


class SeedCommandTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.items = json.loads(DEFAULT_FILE.read_text(encoding="utf-8"))["offres"]
        seed()

    def test_every_offer_is_loaded(self):
        self.assertEqual(Offer.objects.count(), len(self.items))
        self.assertEqual(Provider.objects.count(), len({i["institution"] for i in self.items}))

    def test_seed_is_idempotent(self):
        rules_before = EligibilityRule.objects.count()
        seed()
        self.assertEqual(Offer.objects.count(), len(self.items))
        self.assertEqual(EligibilityRule.objects.count(), rules_before)

    def test_fields_are_mapped(self):
        offer = Offer.objects.get(slug="enda-mawssem")
        self.assertEqual(offer.offer_type, Offer.OfferType.CREDIT)
        self.assertEqual(offer.status, Offer.Status.ACTIVE)
        self.assertEqual(offer.source_type, Offer.SourceType.OFFICIAL)
        self.assertEqual(offer.amount_min, Decimal("500"))
        self.assertEqual(offer.amount_max, Decimal("5000"))
        self.assertEqual(offer.checked_on, date(2026, 12, 4))
        self.assertIn("agriculteurs", offer.target_audiences)
        self.assertEqual(offer.provider.kind, Provider.Kind.MICROFINANCE)
        self.assertEqual(offer.provider.website, "https://www.endatamweel.tn")

    def test_rules_are_created(self):
        offer = Offer.objects.get(slug="enda-mawssem")
        age = offer.rules.get(criterion="age")
        self.assertEqual((age.operator, age.value), ("between", [18, 65]))
        self.assertTrue(offer.rules.filter(criterion="residency").exists())
        insurance = Offer.objects.get(slug="enda-micro-assurance-vie")
        self.assertEqual(insurance.offer_type, Offer.OfferType.INSURANCE)
        self.assertTrue(insurance.rules.filter(criterion="existing_client").exists())

    def test_every_offer_has_a_source(self):
        self.assertFalse(Offer.objects.filter(source_url="").exists())

    def test_missing_file_is_an_error(self):
        with self.assertRaises(CommandError):
            call_command("seed_catalogue", file=DEFAULT_FILE.with_name("absent.json"), stdout=StringIO())

