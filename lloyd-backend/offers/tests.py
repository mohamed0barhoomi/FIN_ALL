import json
import tempfile
from io import StringIO
from pathlib import Path

from django.core.management import CommandError, call_command
from django.test import TestCase
from rest_framework.test import APIClient

from .importing import DEFAULT_DATA_DIR, import_all, load_records, segments_from_published, verify_all
from .models import Agency, Company, Product, ProductVariant


class SeededTestCase(TestCase):
    """Charge les vrais fichiers data/assurance une fois par classe de tests."""

    @classmethod
    def setUpTestData(cls):
        import_all(DEFAULT_DATA_DIR)

    def setUp(self):
        self.api = APIClient()


class ImportTests(SeededTestCase):
    def test_counts_match_files(self):
        for name, model in (("companies", Company), ("products", Product), ("agencies", Agency)):
            self.assertEqual(model.objects.count(), len(load_records(DEFAULT_DATA_DIR, name)), name)

    def test_database_matches_files_value_for_value(self):
        self.assertEqual(verify_all(DEFAULT_DATA_DIR), [])

    def test_import_is_idempotent(self):
        import_all(DEFAULT_DATA_DIR)
        self.assertEqual(Product.objects.count(), len(load_records(DEFAULT_DATA_DIR, "products")))
        self.assertEqual(verify_all(DEFAULT_DATA_DIR), [])

    def test_no_value_invented_for_agencies_without_coordinates(self):
        withheld = Agency.objects.filter(raw__coordinates_note__isnull=False)
        self.assertTrue(withheld.exists())
        for agency in withheld:
            self.assertIsNone(agency.latitude)
            self.assertNotEqual(agency.location_precision, Agency.Precision.EXACT)

    def test_companies_not_collected_are_not_listed_with_reason(self):
        for code in ("co-astree", "co-g-a-t-assurances", "co-uib-assurances", "co-zitouna-takaful", "co-al-baraka-assurances", "co-bna-assurances"):
            c = Company.objects.get(code=code)
            self.assertEqual(c.products_status, Company.ProductsStatus.NOT_LISTED, code)
            self.assertTrue(c.not_listed_reason)
            self.assertEqual(c.products.count(), 0)
        self.assertEqual(Company.objects.get(code="co-lloyd-tunisien").products_status, Company.ProductsStatus.LISTED)

    def test_no_credit_offer_remains(self):
        self.assertFalse(Product.objects.filter(name__icontains="microcrédit").exists())

    def test_variants_are_imported_in_order(self):
        p = Product.objects.get(code="pr-biat-assurance-auto-particuliers")
        self.assertEqual([v.name for v in p.variants.all()], [v["name"] for v in p.raw["variants"]])

    def test_seed_command_verifies(self):
        out = StringIO()
        call_command("seed_catalogue", stdout=out)
        self.assertIn("identique", out.getvalue())

    def test_verify_detects_a_difference(self):
        Product.objects.filter(code="pr-biat-assurance-auto-particuliers").update(name="Modifié")
        with self.assertRaises(CommandError):
            call_command("verify_catalogue", stdout=StringIO(), stderr=StringIO())

    def test_geocode_cache_gives_approximate_position_only(self):
        agency = Agency.objects.filter(latitude__isnull=True).exclude(locality__isnull=True).first()
        key = f"{agency.raw.get('locality_published') or ''}|{agency.raw.get('governorate') or ''}"
        with tempfile.TemporaryDirectory() as tmp:
            for f in Path(DEFAULT_DATA_DIR).glob("*.json"):
                if f.name != "geocode_cache.json":
                    (Path(tmp) / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
            (Path(tmp) / "geocode_cache.json").write_text(json.dumps({key: {"lat": "35.5", "lon": "10.1"}}), encoding="utf-8")
            import_all(tmp)
        agency.refresh_from_db()
        self.assertIsNone(agency.latitude)
        self.assertEqual(agency.approx_latitude, 35.5)
        self.assertEqual(agency.location_precision, Agency.Precision.LOCALITY)


class SegmentTests(TestCase):
    def test_segments_from_published_label(self):
        self.assertEqual(segments_from_published("professionnels & entreprises"), ["professionnels", "entreprises"])
        self.assertEqual(segments_from_published("Artisans, Commerçants"), ["professionnels"])
        self.assertEqual(segments_from_published("agriculteurs"), ["agriculteurs"])
        self.assertEqual(segments_from_published(None), [])


class CatalogueApiTests(SeededTestCase):
    def test_companies_list(self):
        r = self.api.get("/api/companies/?page_size=50")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["count"], 30)
        ftusa = [c for c in r.data["results"] if c["ftusa_order"] is not None]
        self.assertEqual(len(ftusa), 24)
        self.assertEqual(r.data["results"][0]["ftusa_order"], 1)  # FTUSA d'abord, organismes ajoutes ensuite
        enda = next(c for c in r.data["results"] if c["id"] == "imf-enda-tamweel")
        self.assertEqual(enda["provider_type"], "microfinance")
        astree = next(c for c in r.data["results"] if c["id"] == "co-astree")
        self.assertEqual(astree["products_status"], "not_listed")

    def test_company_detail_and_404(self):
        self.assertEqual(self.api.get("/api/companies/co-lloyd-tunisien/").data["name"], Company.objects.get(code="co-lloyd-tunisien").name)
        self.assertEqual(self.api.get("/api/companies/inconnue/").status_code, 404)

    def test_products_list_paginated(self):
        r = self.api.get("/api/products/")
        self.assertEqual(r.data["count"], 338)
        self.assertEqual(len(r.data["results"]), 20)
        self.assertNotIn("pricing", r.data["results"][0])

    def test_product_filters(self):
        for params, check in (
            ("category=health", lambda p: p["category"] == "health"),
            ("company=co-lloyd-tunisien", lambda p: p["company"]["id"] == "co-lloyd-tunisien"),
            ("segment=agriculteurs", lambda p: "agriculteurs" in p["segments"]),
            ("status=incomplete", lambda p: p["status"] == "incomplete"),
        ):
            r = self.api.get(f"/api/products/?{params}&page_size=100")
            self.assertEqual(r.status_code, 200, params)
            self.assertTrue(r.data["count"] > 0, params)
            self.assertTrue(all(check(p) for p in r.data["results"]), params)
        self.assertEqual(self.api.get("/api/products/?microinsurance=true").data["count"], 6)
        self.assertEqual(self.api.get("/api/products/?category=xyz").status_code, 400)

    def test_product_search(self):
        r = self.api.get("/api/products/?search=automobile")
        self.assertTrue(r.data["count"] > 0)
        self.assertEqual(self.api.get("/api/products/?search=zzzzzz").data["count"], 0)

    def test_product_detail(self):
        r = self.api.get("/api/products/pr-biat-multirisque-habitation/")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data["variants"])
        for key in ("coverages", "exclusions", "eligibility", "subscription_documents", "claims", "sources", "pricing"):
            self.assertIn(key, r.data)
        self.assertEqual(self.api.get("/api/products/inconnu/").status_code, 404)

    def test_compare(self):
        r = self.api.get("/api/products/compare/?ids=pr-biat-assurance-auto-particuliers,pr-biat-multirisque-habitation")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data["products"]), 2)
        self.assertTrue(any(d["differs"] for d in r.data["differences"]))
        self.assertEqual(self.api.get("/api/products/compare/?ids=pr-biat-assurance-auto-particuliers").status_code, 400)
        self.assertEqual(self.api.get("/api/products/compare/?ids=a,b").status_code, 400)

    def test_agencies_filters(self):
        r = self.api.get("/api/agencies/?governorate=sousse&page_size=100")
        self.assertTrue(r.data["count"] > 0)
        self.assertTrue(all(a["governorate"] == "Sousse" for a in r.data["results"]))
        r = self.api.get("/api/agencies/?company=co-star&type=agence")
        self.assertTrue(all(a["company"]["id"] == "co-star" for a in r.data["results"]))
        r = self.api.get("/api/agencies/?has_position=false&page_size=100")
        self.assertTrue(all(a["location_precision"] == "none" for a in r.data["results"]))

    def test_agency_map_excludes_unplaced(self):
        r = self.api.get("/api/agencies/map/")
        self.assertEqual(len(r.data), Agency.objects.exclude(location_precision="none").count())
        self.assertTrue(all(a["lat"] is not None for a in r.data))

    def test_nearest_agencies_sorted(self):
        r = self.api.get("/api/agencies/nearest/?lat=35.8256&lng=10.6369&limit=5")
        self.assertEqual(r.status_code, 200)
        d = [a["distance_km"] for a in r.data]
        self.assertEqual(d, sorted(d))
        self.assertEqual(self.api.get("/api/agencies/nearest/").status_code, 400)

    def test_reference_values_and_sources(self):
        r = self.api.get("/api/reference-values/")
        self.assertEqual(len(r.data["governorates"]), 24)
        self.assertIn("health", [c["code"] for c in r.data["categories"]])
        self.assertEqual(len(self.api.get("/api/source-checks/").data), 85)
        self.assertEqual(self.api.get("/api/intermediaries/").data["count"], 28)
        self.assertEqual(self.api.get("/api/products/?microinsurance=true").data["count"], 6)

    def test_old_credit_routes_are_gone(self):
        self.assertEqual(self.api.get("/api/offers/").status_code, 404)
        self.assertEqual(self.api.get("/api/providers/").status_code, 404)


class KashyCompatibilityTests(SeededTestCase):
    def test_kashy_flag_and_filter(self):
        r = self.api.get("/api/products/?kashy=true&page_size=50").data
        ids = {p["id"] for p in r["results"]}
        self.assertEqual(ids, {"pr-carte-vie-assurance-emprunteur", "pr-star-emprunteur",
                               "pr-mae-assurance-temporaire-deces-emprunteur", "pr-maghrebia-vie-assurance-emprunteur"})
        self.assertTrue(all(p["kashy_compatible"] for p in r["results"]))
        biat = self.api.get("/api/products/pr-biat-assurances-en-couverture-de-prets/").data
        self.assertFalse(biat["kashy_compatible"])  # couvre les prets de la banque BIAT
        tool = self.api.get("/api/tools/products/?kashy=true&limit=20").json()["data"]
        self.assertEqual(tool["total"], 4)
        self.assertTrue(all(p["kashy_compatible"] for p in tool["results"]))
