from django.http import Http404

from accounts.models import ClientProfile, normalize_phone
from offers.kashy import is_kashy_compatible

from .engine import CATEGORY_LABELS, Request, recommend
from .models import RecommendationLog


def item(ev):
    p = ev.product
    return {
        "product_id": p.code, "name": p.name, "company_id": p.company.code, "company_name": p.company.name,
        "category": p.category, "category_label": CATEGORY_LABELS.get(p.category, p.category),
        "is_microinsurance": p.is_microinsurance, "kashy_compatible": is_kashy_compatible(p), "score": ev.score, "score_breakdown": ev.breakdown,
        "reasons": ev.reasons, "to_verify": ev.to_verify, "local_agencies": ev.local_agencies,
        "status": p.status, "source_url": p.source_url,
    }


def run_recommendation(data, channel="web"):
    """data : champs valides de RecommendationRequestSerializer."""
    client = None
    phone = (data.get("phone") or "").strip()
    if phone:
        client = ClientProfile.objects.filter(phone=normalize_phone(phone)).first()
        if client is None:
            raise Http404("Aucun profil client pour ce numéro.")
    def pick(field, profile_field=None):
        value = data.get(field)
        if value in (None, "") and client is not None:
            value = getattr(client, profile_field or field)
        return value or None

    income = pick("monthly_income")
    req = Request(
        governorate=pick("governorate", "region"),
        activity=pick("activity"),
        income_frequency=pick("income_frequency"),
        monthly_income=float(income) if income is not None else None,
        category=data.get("category") or None,
        segment=data.get("segment") or None,
        age=data.get("age"),
        need=data.get("need") or None,
        microinsurance=bool(data.get("microinsurance")),
        limit=data.get("limit") or 5,
    )
    result = recommend(req)
    RecommendationLog.objects.create(
        client=client, category=req.category or "", segment=result["client"]["segment"] or "",
        governorate=result["client"]["governorate"] or "", income_frequency=req.income_frequency or "",
        result_count=result["eligible_count"], channel=channel,
    )
    result["recommendations"] = [item(ev) for ev in result["recommendations"]]
    result["client"]["phone"] = client.phone if client else None
    return result
