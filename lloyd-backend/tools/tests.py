from accounts.models import ClientProfile
from offers.tests import SeededTestCase
from subscriptions.models import ContactRequest

BASE = "/api/tools/"
PRODUCT_KEYS = {"id", "name", "company_id", "company_name", "category", "segment", "is_microinsurance", "short_description", "status", "source_url"}
DETAIL_KEYS = PRODUCT_KEYS | {"description", "coverages", "variants", "exclusions", "eligibility", "subscription_documents",
                              "subscription_channels", "claim_steps", "claim_documents"}
AGENCY_KEYS = {"id", "name", "company_id", "company_name", "agency_type", "address", "locality", "governorate", "phones", "email",
               "latitude", "longitude", "approx_latitude", "approx_longitude", "location_precision", "distance_km", "map_url",
               "status", "source_url"}


class ToolsContractTests(SeededTestCase):
    def ok(self, response, status=200):
        self.assertEqual(response.status_code, status, response.content[:500])
        self.assertTrue(response.data["ok"])
        return response.data["data"]

    def err(self, response, code, status=400):
        self.assertEqual(response.status_code, status)
        self.assertFalse(response.data["ok"])
        self.assertEqual(response.data["error"]["code"], code)
        self.assertTrue(response.data["error"]["message"])

    def test_reference_values(self):
        d = self.ok(self.api.get(BASE + "reference-values/"))
        self.assertEqual(set(d) >= {"categories", "segments", "governorates", "agency_types"}, True)

    def test_search_products(self):
        d = self.ok(self.api.get(BASE + "products/?query=santé&limit=3"))
        self.assertLessEqual(len(d["results"]), 3)
        self.assertTrue(PRODUCT_KEYS <= set(d["results"][0]))
        d = self.ok(self.api.get(BASE + "products/?category=vehicle&company_id=co-star"))
        self.assertTrue(all(p["category"] == "vehicle" and p["company_id"] == "co-star" for p in d["results"]))
        self.err(self.api.get(BASE + "products/?category=credit"), "invalid_input")

    def test_get_product(self):
        d = self.ok(self.api.get(BASE + "products/pr-biat-assurance-auto-particuliers/"))
        self.assertTrue(DETAIL_KEYS <= set(d))
        self.assertTrue(d["variants"])
        self.err(self.api.get(BASE + "products/inconnu/"), "not_found", 404)

    def test_compare(self):
        d = self.ok(self.api.post(BASE + "compare/", {"product_ids": ["pr-biat-assurance-auto-particuliers", "pr-biat-multirisque-habitation"]}, format="json"))
        self.assertEqual(len(d["products"]), 2)
        self.assertIn("values_by_product", d["differences"][0])
        self.err(self.api.post(BASE + "compare/", {"product_ids": ["x"]}, format="json"), "invalid_input")

    def test_recommend(self):
        d = self.ok(self.api.post(BASE + "recommend/", {"governorate": "Sfax", "category": "health"}, format="json"))
        rec = d["recommendations"][0]
        self.assertTrue({"product_id", "name", "company_name", "score", "score_breakdown", "reasons", "to_verify", "status", "source_url"} <= set(rec))
        self.assertIn("excluded_count", d)
        self.err(self.api.post(BASE + "recommend/", {"phone": "29999999"}, format="json"), "not_found", 404)

    def test_find_agencies(self):
        d = self.ok(self.api.get(BASE + "agencies/?governorate=Monastir&limit=3"))
        self.assertTrue(AGENCY_KEYS <= set(d["results"][0]))
        self.assertTrue(all(a["governorate"] == "Monastir" for a in d["results"]))
        d = self.ok(self.api.get(BASE + "agencies/?latitude=36.8&longitude=10.18&limit=5"))
        dist = [a["distance_km"] for a in d["results"]]
        self.assertEqual(dist, sorted(dist))
        self.assertTrue(d["results"][0]["map_url"].startswith("https://www.openstreetmap.org/"))
        self.err(self.api.get(BASE + "agencies/?latitude=abc"), "invalid_input")

    def test_get_company(self):
        d = self.ok(self.api.get(BASE + "companies/co-astree/"))
        self.assertEqual(d["products_status"], "not_listed")
        self.assertTrue(d["not_listed_reason"])
        self.assertTrue({"id", "name", "type", "head_office", "phones", "website", "product_count", "agency_count", "source_url"} <= set(d))
        self.err(self.api.get(BASE + "companies/x/"), "not_found", 404)

    def test_get_or_create_client(self):
        payload = {"phone": "20 777 888", "full_name": "Hedi", "governorate": "Gafsa", "activity": "artisan", "income_frequency": "weekly"}
        self.err(self.api.post(BASE + "clients/", payload, format="json"), "invalid_input")  # sans consentement
        d = self.ok(self.api.post(BASE + "clients/", {**payload, "consent_given": True}, format="json"), 201)
        self.assertTrue(d["created"])
        self.assertEqual(d["phone"], "+21620777888")
        d = self.ok(self.api.post(BASE + "clients/", {"phone": "20777888"}, format="json"))
        self.assertFalse(d["created"])
        self.err(self.api.post(BASE + "clients/", {"phone": "20999000", "consent_given": True}, format="json"), "invalid_input")

    def test_create_contact_request(self):
        ClientProfile.objects.create(phone="20121212", full_name="Rim", region="Tunis", activity="x", income_frequency="monthly")
        d = self.ok(self.api.post(BASE + "contact-requests/", {"phone": "20121212", "product_id": "pr-biat-assurance-auto-particuliers",
                                                               "consent_given": True}, format="json"), 201)
        self.assertEqual(d["status"], "new")
        self.assertTrue(ContactRequest.objects.filter(pk=d["request_id"]).exists())
        self.err(self.api.post(BASE + "contact-requests/", {"phone": "20121212", "product_id": "x", "consent_given": True}, format="json"), "invalid_input")
