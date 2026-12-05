from django.db.models import Count
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import ClientProfile
from claims.models import DemoClaim
from matching.models import RecommendationLog
from offers.models import GOVERNORATES, Agency, Category, Company, Intermediary, Product, Status
from subscriptions.models import DEMO_LABEL, ContactRequest, DemoContract


def counts(qs, field):
    return {row[field]: row["n"] for row in qs.values(field).annotate(n=Count("id")).order_by()}


def labelled(counter, choices):
    labels = dict(choices)
    return [{"code": k, "label": labels.get(k, k), "count": v} for k, v in sorted(counter.items(), key=lambda x: (-x[1], str(x[0])))]


def compute_kpis():
    agencies = counts(Agency.objects.all(), "governorate")
    per_gov = [{"governorate": g, "agencies": agencies.get(g, 0)} for g in GOVERNORATES]
    ranked = sorted(per_gov, key=lambda r: (r["agencies"], r["governorate"]))
    products_total = Product.objects.count()
    micro = Product.objects.filter(is_microinsurance=True).count()
    companies = Company.objects.annotate(n=Count("products")).order_by("ftusa_order")
    status_choices = Status.choices
    return {
        "coverage": {
            "agencies_total": Agency.objects.count(),
            "agencies_per_governorate": per_gov,
            "least_covered_governorates": ranked[:5],
            "agencies_without_governorate": agencies.get(None, 0),
            "agencies_by_position": labelled(counts(Agency.objects.all(), "location_precision"), Agency.Precision.choices),
            "agencies_by_company": [
                {"company_id": c.code, "company": c.name, "agencies": c.n_ag}
                for c in Company.objects.annotate(n_ag=Count("agencies")).filter(n_ag__gt=0).order_by("-n_ag")
            ],
            "intermediaries_total": Intermediary.objects.count(),
        },
        "catalogue": {
            "products_total": products_total,
            "products_per_category": labelled(counts(Product.objects.all(), "category"), Category.choices),
            "microinsurance": {
                "count": micro, "total": products_total,
                "share_percent": round(100 * micro / products_total, 1) if products_total else 0,
            },
            "takaful_products": Product.objects.filter(is_takaful=True).count(),
            "products_by_company": [{"company_id": c.code, "company": c.name, "products": c.n} for c in companies],
            "companies_listed": companies.filter(products_status=Company.ProductsStatus.LISTED).count(),
            "companies_not_listed": [
                {"company_id": c.code, "company": c.name, "reason": c.not_listed_reason}
                for c in companies.filter(products_status=Company.ProductsStatus.NOT_LISTED)
            ],
        },
        "data_quality": {
            name: labelled(counts(model.objects.all(), "status"), status_choices)
            for name, model in (("companies", Company), ("products", Product), ("agencies", Agency), ("intermediaries", Intermediary))
        },
        "usage": {
            "client_profiles": ClientProfile.objects.count(),
            "client_profiles_per_governorate": [{"governorate": k, "count": v} for k, v in sorted(counts(ClientProfile.objects.all(), "region").items(), key=lambda x: -x[1])],
            "contact_requests": ContactRequest.objects.count(),
            "contact_requests_per_governorate": [
                {"governorate": r["client__region"], "count": r["n"]}
                for r in ContactRequest.objects.values("client__region").annotate(n=Count("id")).order_by("-n")
            ],
            "contact_requests_per_status": labelled(counts(ContactRequest.objects.all(), "status"), ContactRequest.Status.choices),
            "recommendation_requests": RecommendationLog.objects.count(),
            "recommendation_requests_per_category": labelled(
                {(k or "toutes"): v for k, v in counts(RecommendationLog.objects.all(), "category").items()},
                list(Category.choices) + [("toutes", "Toutes catégories")]),
            "recommendation_requests_per_channel": counts(RecommendationLog.objects.all(), "channel"),
        },
        "demo": {
            "label": DEMO_LABEL,
            "contracts_per_status": labelled(counts(DemoContract.objects.all(), "status"), DemoContract.Status.choices),
            "claims_per_status": labelled(counts(DemoClaim.objects.all(), "status"), DemoClaim.Status.choices),
        },
    }


class KpiView(APIView):
    @extend_schema(summary="Indicateurs d'inclusion (KPI)", tags=["kpi"], responses=OpenApiTypes.OBJECT,
                   description="Comptages réels de la base : couverture par gouvernorat, catalogue, qualité des données, usage, démo.")
    def get(self, request):
        return Response(compute_kpis())
