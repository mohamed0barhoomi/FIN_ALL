from offers.models import Agency, Product
from offers.tests import SeededTestCase


class KpiTests(SeededTestCase):
    def test_kpi_real_counts(self):
        self.api.post("/api/recommendations/", {"category": "health"}, format="json")
        r = self.api.get("/api/kpi/")
        self.assertEqual(r.status_code, 200)
        cov = r.data["coverage"]
        self.assertEqual(len(cov["agencies_per_governorate"]), 24)
        self.assertEqual(sum(g["agencies"] for g in cov["agencies_per_governorate"]) + cov["agencies_without_governorate"], Agency.objects.count())
        self.assertEqual(len(cov["least_covered_governorates"]), 5)
        self.assertEqual(sum(x["count"] for x in cov["agencies_by_position"]), Agency.objects.count())
        cat = r.data["catalogue"]
        self.assertEqual(sum(x["count"] for x in cat["products_per_category"]), Product.objects.count())
        self.assertEqual(cat["companies_listed"] + len(cat["companies_not_listed"]), 30)
        self.assertEqual(cat["microinsurance"]["count"], 6)
        self.assertEqual(r.data["usage"]["recommendation_requests"], 1)
        self.assertIn("Démonstration", r.data["demo"]["label"])
