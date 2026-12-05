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


class CatalogueApiTests(TestCase):
    """API publique en lecture seule, verifiee contre le catalogue JSON seede."""

    @classmethod
    def setUpTestData(cls):
        cls.items = json.loads(DEFAULT_FILE.read_text(encoding="utf-8"))["offres"]
        seed()

    def get(self, url, **params):
        response = self.client.get(url, params)
        self.assertEqual(response.status_code, 200, response.content[:300])
        return response.json()

    def all_slugs(self, **params):
        """Toutes les pages d'une liste d'offres filtree."""
        slugs, url = [], "/api/offers/"
        data = self.get(url, **params)
        while True:
            slugs += [o["slug"] for o in data["results"]]
            if not data["next"]:
                return slugs
            data = self.client.get(data["next"]).json()

    def expected(self, predicate):
        return sorted(i["id"] for i in self.items if predicate(i))

    # Listes et pagination
    def test_offer_list_is_paginated_by_20(self):
        data = self.get("/api/offers/")
        self.assertEqual(data["count"], len(self.items))
        self.assertEqual(len(data["results"]), 20)
        self.assertIsNotNone(data["next"])
        page2 = self.get("/api/offers/", page=2)
        self.assertEqual(len(page2["results"]), len(self.items) - 20)
        self.assertEqual(sorted(self.all_slugs()), sorted(i["id"] for i in self.items))

    def test_offer_list_item_has_provider_summary(self):
        offer = self.get("/api/offers/")["results"][0]
        self.assertEqual(set(offer["provider"]), {"slug", "name", "kind"})

    def test_provider_list_and_detail(self):
        data = self.get("/api/providers/")
        self.assertEqual(data["count"], len({i["institution"] for i in self.items}))
        enda = self.get("/api/providers/enda-tamweel/")
        self.assertEqual(enda["name"], "Enda Tamweel")
        self.assertEqual(enda["offer_count"], sum(i["institution"] == "Enda Tamweel" for i in self.items))
        self.assertEqual(self.client.get("/api/providers/inconnu/").status_code, 404)

    # Detail
    def test_offer_detail_has_provider_and_rules(self):
        data = self.get("/api/offers/enda-mawssem/")
        self.assertEqual(data["name"], "Credit Mawssem")
        self.assertEqual(data["provider"]["slug"], "enda-tamweel")
        self.assertIn({"criterion": "age", "operator": "between", "value": [18, 65],
                       "label": "Avoir entre 18 et 65 ans", "is_mandatory": True}, data["rules"])
        self.assertEqual(data["source_url"], next(i for i in self.items if i["id"] == "enda-mawssem")["source_url"])

    def test_unknown_offer_returns_404(self):
        self.assertEqual(self.client.get("/api/offers/offre-inconnue/").status_code, 404)

    # Filtres
    def test_filter_offer_type(self):
        self.assertEqual(sorted(self.all_slugs(offer_type="insurance")), self.expected(lambda i: i["type"] == "assurance"))
        self.assertEqual(sorted(self.all_slugs(offer_type="credit")), self.expected(lambda i: i["type"] == "credit"))
        self.assertEqual(self.client.get("/api/offers/", {"offer_type": "voiture"}).status_code, 400)

    def test_filter_provider(self):
        self.assertEqual(sorted(self.all_slugs(provider="enda-tamweel")), self.expected(lambda i: i["institution"] == "Enda Tamweel"))
        self.assertEqual(self.all_slugs(provider="inconnu"), [])

    def test_filter_target_audience(self):
        self.assertEqual(sorted(self.all_slugs(target_audience="femmes")), self.expected(lambda i: "femmes" in i["public"]))
        # Element exact : "femmes" ne renvoie pas "femmes rurales" seul.
        self.assertNotIn("microcred-credits-tpe", self.all_slugs(target_audience="femmes"))
        self.assertIn("microcred-credits-tpe", self.all_slugs(target_audience="femmes rurales"))

    def test_filters_combine(self):
        self.assertEqual(
            sorted(self.all_slugs(offer_type="insurance", provider="enda-tamweel")),
            self.expected(lambda i: i["type"] == "assurance" and i["institution"] == "Enda Tamweel"),
        )

    # Recherche
    def test_search_name_and_description(self):
        def matches(i, term):
            return term in i["produit"].lower() or term in (i["description"] or "").lower()

        self.assertEqual(sorted(self.all_slugs(search="agricole")), self.expected(lambda i: matches(i, "agricole")))
        self.assertEqual(sorted(self.all_slugs(search="HOSPITALISATION")), self.expected(lambda i: matches(i, "hospitalisation")))
        self.assertEqual(self.all_slugs(search="zzz-introuvable"), [])

    # Lecture seule et publique
    def test_api_is_read_only_and_public(self):
        self.assertEqual(self.client.post("/api/offers/", {}).status_code, 405)
        self.assertEqual(self.client.delete("/api/offers/enda-mawssem/").status_code, 405)

    # Montant demande et tri par montant
    @staticmethod
    def covers(item, amount):
        lo, hi = item["montant_min_dt"], item["montant_max_dt"]
        return (lo is None or lo <= amount) and (hi is None or hi >= amount)

    def test_filter_amount(self):
        for amount in (300, 5000, 25000, 100000):
            self.assertEqual(sorted(self.all_slugs(amount=amount)), self.expected(lambda i: self.covers(i, amount)), amount)
        # Offres sans aucun montant publie : toujours incluses (inconnu != non eligible).
        no_amount = self.expected(lambda i: i["montant_min_dt"] is None and i["montant_max_dt"] is None)
        self.assertTrue(no_amount)
        self.assertTrue(set(no_amount) <= set(self.all_slugs(amount=100000)))

    def test_filter_amount_combines_with_type(self):
        self.assertEqual(
            sorted(self.all_slugs(amount=300, offer_type="credit")),
            self.expected(lambda i: i["type"] == "credit" and self.covers(i, 300)),
        )

    def test_invalid_amount_is_rejected(self):
        self.assertEqual(self.client.get("/api/offers/", {"amount": "-1"}).status_code, 400)
        self.assertEqual(self.client.get("/api/offers/", {"amount": "beaucoup"}).status_code, 400)

    def ordered(self, field, **params):
        results = []
        data = self.get("/api/offers/", ordering=field, **params)
        while True:
            results += data["results"]
            if not data["next"]:
                return results
            data = self.client.get(data["next"]).json()

    def test_ordering_by_amount_max_descending(self):
        values = [o["amount_max"] for o in self.ordered("-amount_max")]
        known = [float(v) for v in values if v is not None]
        self.assertEqual(known, sorted(known, reverse=True))
        self.assertEqual(known[0], max(i["montant_max_dt"] for i in self.items if i["montant_max_dt"] is not None))
        # Les offres sans montant viennent apres en tri decroissant.
        self.assertEqual(values[len(known):], [None] * (len(values) - len(known)))
        self.assertEqual(len(values), len(self.items))

    def test_ordering_by_amount_min_ascending(self):
        values = [o["amount_min"] for o in self.ordered("amount_min", offer_type="credit")]
        nulls = values.count(None)
        self.assertEqual(values[:nulls], [None] * nulls)
        known = [float(v) for v in values[nulls:]]
        self.assertEqual(known, sorted(known))
        self.assertEqual(known[0], min(i["montant_min_dt"] for i in self.items if i["montant_min_dt"] is not None))

    def test_ordering_is_stable_across_pages(self):
        slugs = [o["slug"] for o in self.ordered("amount_max")]
        self.assertEqual(len(slugs), len(set(slugs)))
        self.assertEqual(slugs, [o["slug"] for o in self.ordered("amount_max")])

    def test_filters_are_documented_with_examples(self):
        schema = self.client.get("/api/schema/").content.decode()
        for name in ("offer_type", "provider", "target_audience", "amount", "ordering", "search", "page"):
            self.assertIn(f"name: {name}", schema)
        self.assertIn("enda-tamweel", schema)
        self.assertIn("/api/offers/{slug}/", schema)
