from rest_framework.test import APIClient

from accounts.models import ClientProfile
from offers.models import Product
from offers.tests import SeededTestCase

from .engine import SCORING_TABLE, age_bounds, segment_from_activity
from .models import RecommendationLog

URL = "/api/recommendations/"


class EngineHelpersTests(SeededTestCase):
    def test_segment_from_activity(self):
        self.assertEqual(segment_from_activity("Agriculteur (oliviers)"), "agriculteurs")
        self.assertEqual(segment_from_activity("commerçante au souk"), "professionnels")
        self.assertEqual(segment_from_activity("fonctionnaire"), "particuliers")
        self.assertIsNone(segment_from_activity("xyz"))
        self.assertIsNone(segment_from_activity(""))

    def test_age_bounds(self):
        self.assertEqual(age_bounds("Être âgé entre 18 et 65 ans"), (18, 65))
        self.assertEqual(age_bounds("de 20 à 60 ans"), (20, 60))
        self.assertEqual(age_bounds("moins de 70 ans"), (None, 70))
        self.assertEqual(age_bounds("au moins 18 ans"), (18, None))
        self.assertIsNone(age_bounds("Propriétaires de bateau"))
        self.assertIsNone(age_bounds(None))


class RecommendationApiTests(SeededTestCase):
    def post(self, **data):
        return self.api.post(URL, data, format="json")

    def test_category_excludes_other_categories_and_scores(self):
        r = self.post(category="health", governorate="Sousse", limit=10)
        self.assertEqual(r.status_code, 200)
        recs = r.data["recommendations"]
        self.assertTrue(recs)
        self.assertTrue(all(x["category"] == "health" for x in recs))
        self.assertIn({"criterion": "category", "points": 3}, recs[0]["score_breakdown"])
        self.assertEqual(r.data["excluded_count"] + r.data["eligible_count"], Product.objects.filter(company__products_status="listed").count())
        self.assertEqual(recs[0]["score"], sum(x["points"] for x in recs[0]["score_breakdown"]))
        scores = [x["score"] for x in recs]
        self.assertEqual(scores, sorted(scores, reverse=True))

    def test_local_agency_points(self):
        r = self.post(category="vehicle", governorate="sousse", limit=20)
        self.assertEqual(r.data["client"]["governorate"], "Sousse")
        with_local = [x for x in r.data["recommendations"] if x["local_agencies"]]
        self.assertTrue(with_local)
        self.assertTrue(all(any(b["criterion"] == "local_agency" for b in x["score_breakdown"]) for x in with_local))

    def test_missing_governorate_goes_to_verify(self):
        r = self.post(category="vehicle")
        self.assertTrue(any("Gouvernorat non indiqué" in t for t in r.data["recommendations"][0]["to_verify"]))

    def test_segment_derived_from_activity_is_flagged(self):
        r = self.post(activity="agriculteur", limit=20)
        self.assertTrue(r.data["client"]["segment_derived_from_activity"])
        reasons = [reason for x in r.data["recommendations"] for reason in x["reasons"]]
        self.assertTrue(any("(déduit de votre activité)" in reason for reason in reasons))

    def test_explicit_segment_excludes_incompatible_products(self):
        r = self.post(segment="particuliers", limit=20)
        self.assertTrue(any("Offre destinée aux" in e["reason"] for e in r.data["excluded_reasons"]))
        for x in r.data["recommendations"]:
            segs = Product.objects.get(code=x["product_id"]).segments
            self.assertTrue(not segs or "particuliers" in segs)

    def test_derived_segment_never_excludes(self):
        r = self.post(activity="agriculteur")
        self.assertFalse(any("Offre destinée aux" in e["reason"] for e in r.data["excluded_reasons"]))

    def test_age_rule(self):
        product = next(p for p in Product.objects.filter(company__products_status="listed") if age_bounds(p.eligibility))
        lo, hi = age_bounds(product.eligibility)
        ok_age = lo if lo is not None else hi
        out_age = (hi + 5) if hi is not None else max(0, lo - 5)
        r = self.post(category=product.category, age=ok_age, limit=20)
        rec = next((x for x in r.data["recommendations"] if x["product_id"] == product.code), None)
        if rec:
            self.assertIn({"criterion": "age", "points": 1}, rec["score_breakdown"])
        r = self.post(category=product.category, age=out_age, limit=20)
        self.assertNotIn(product.code, [x["product_id"] for x in r.data["recommendations"]])
        self.assertTrue(any(e["reason"].startswith("Âge") for e in r.data["excluded_reasons"]))

    def test_unknown_age_goes_to_verify(self):
        product = next(p for p in Product.objects.filter(company__products_status="listed") if age_bounds(p.eligibility))
        r = self.post(category=product.category, limit=20)
        rec = next(x for x in r.data["recommendations"] if x["product_id"] == product.code) if any(
            x["product_id"] == product.code for x in r.data["recommendations"]) else None
        if rec:
            self.assertTrue(any("Condition d'âge" in t for t in rec["to_verify"]))

    def test_irregular_income_note_and_price_note(self):
        r = self.post(income_frequency="irregular", category="health")
        tv = r.data["recommendations"][0]["to_verify"]
        self.assertTrue(any("plusieurs fois" in t for t in tv))
        self.assertTrue(any("Tarif non publié" in t for t in tv))

    def test_profile_by_phone(self):
        ClientProfile.objects.create(phone="20111222", full_name="Test", region="Kairouan", activity="agriculteur", income_frequency="seasonal")
        r = self.post(phone="20 111 222", category="agricultural")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data["client"]["governorate"], "Kairouan")
        self.assertEqual(r.data["client"]["phone"], "+21620111222")
        self.assertEqual(self.post(phone="29999999").status_code, 404)

    def test_invalid_input(self):
        self.assertEqual(self.post(category="credit").status_code, 400)
        self.assertEqual(self.post(limit=0).status_code, 400)

    def test_requests_are_logged(self):
        self.post(category="life")
        self.assertEqual(RecommendationLog.objects.filter(category="life").count(), 1)

    def test_scoring_table_endpoint(self):
        r = self.api.get("/api/recommendations/scoring/")
        self.assertEqual(r.data["scoring"], SCORING_TABLE)


class IndividualVsGroupTests(SeededTestCase):
    def test_professional_gets_point_for_individual_products_and_group_note(self):
        r = self.api.post(URL, {"activity": "couturière", "category": "health", "governorate": "Sfax", "limit": 20}, format="json")
        recs = r.data["recommendations"]
        open_ones = [x for x in recs if {"criterion": "open_to_individuals", "points": 1} in x["score_breakdown"]]
        self.assertTrue(open_ones)
        for x in open_ones:
            self.assertIn("particuliers", Product.objects.get(code=x["product_id"]).segments)
        group = [x for x in recs if any("Contrat de groupe" in t for t in x["to_verify"])]
        self.assertTrue(group)
        # a score egal, un contrat individuel passe avant un contrat de groupe
        for a, b in zip(recs, recs[1:]):
            if a["score"] == b["score"] and any("Contrat de groupe" in t for t in a["to_verify"]):
                self.assertTrue(any("Contrat de groupe" in t for t in b["to_verify"]))


class MicroinsuranceFilterTests(SeededTestCase):
    def test_recommend_microinsurance_only(self):
        r = self.api.post("/api/tools/recommend/", {"microinsurance": True, "limit": 20}, format="json").json()["data"]
        self.assertTrue(r["recommendations"])
        self.assertTrue(all(x["is_microinsurance"] for x in r["recommendations"]))
        self.assertEqual(r["eligible_count"], 6)
        self.assertIn("Pas une micro-assurance (filtre micro-assurance uniquement)", [x["reason"] for x in r["excluded_reasons"]])
