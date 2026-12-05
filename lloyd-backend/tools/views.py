"""Endpoints pour le function calling du chatbot (contrat CHATBOT API CONTRACT).

Toutes les reponses : {"ok": true, "data": ...} ou {"ok": false, "error": {"code", "message"}}.
Les valeurs manquantes sont null ; aucun champ du contrat n'est renomme ni retire.
"""
import functools

from django.db.models import F
from django.http import Http404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiExample, OpenApiParameter, extend_schema
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import ClientProfile, normalize_phone
from accounts.serializers import ClientProfileSerializer
from matching.serializers import RecommendationRequestSerializer
from matching.service import run_recommendation
from offers.kashy import is_kashy_compatible, kashy_q
from offers import services
from offers.models import Agency, Category, Company, Product, Segment
from offers.views import load_products_for_compare
from subscriptions.serializers import ContactRequestCreateSerializer, ContactRequestSerializer

CATEGORY_LABELS = dict(Category.choices)
TAGS = ["chatbot (tools)"]


def ok(data, status=200):
    return Response({"ok": True, "data": data}, status=status)


def fail(code, message, status=400):
    return Response({"ok": False, "error": {"code": code, "message": message}}, status=status)


def first_message(detail):
    if isinstance(detail, dict):
        for key, value in detail.items():
            return f"{key}: {first_message(value)}"
    if isinstance(detail, list) and detail:
        return first_message(detail[0])
    return str(detail)


def envelope(method):
    @functools.wraps(method)
    def wrapper(self, request, *args, **kwargs):
        try:
            return method(self, request, *args, **kwargs)
        except ValidationError as exc:
            return fail("invalid_input", first_message(exc.detail))
        except Http404 as exc:
            return fail("not_found", str(exc) or "Introuvable.", status=404)
    return wrapper


def phones(items):
    """Numeros sans doublon, dans l'ordre publie."""
    out = []
    for p in items or []:
        value = (p.get("normalized") or p.get("published")) if isinstance(p, dict) else p
        if value and value not in out:
            out.append(value)
    return out


def to_bool(value):
    if value is None or value == "":
        return None
    return str(value).lower() in ("1", "true", "yes", "oui")


def to_int(value, default, lo, hi):
    try:
        return max(lo, min(hi, int(value)))
    except (TypeError, ValueError):
        return default


def product_summary(p):
    text = p.description
    short = None if not text else (text if len(text) <= 220 else text[:217].rsplit(" ", 1)[0] + "…")
    return {
        "id": p.code, "name": p.name, "company_id": p.company.code, "company_name": p.company.name,
        "category": p.category, "category_label": CATEGORY_LABELS.get(p.category), "segment": p.segment_published or None,
        "segments": p.segments, "is_microinsurance": p.is_microinsurance,
        "kashy_compatible": is_kashy_compatible(p), "short_description": short,
        "status": p.status, "source_url": p.source_url,
    }


def coverage_labels(items):
    return [c.get("label") if isinstance(c, dict) else str(c) for c in items or []]


def product_details(p):
    claims = p.claims or {}
    claim_docs = []
    for key, value in claims.items():
        if key.startswith("documents") and isinstance(value, list):
            claim_docs.extend(value)
    variants = []
    for v in p.variants.all():
        included = [c.get("label") for c in (v.coverages or []) if isinstance(c, dict) and c.get("included") is not False]
        variants.append({"name": v.name, "coverages": included or None, "coverages_text": v.coverages_published})
    data = product_summary(p)
    data.update({
        "description": p.description,
        "coverages": coverage_labels(p.coverages),
        "optional_coverages": coverage_labels(p.optional_coverages),
        "variants": variants,
        "exclusions": p.exclusions,
        "eligibility": p.eligibility,
        "subscription_documents": p.subscription_documents,
        "subscription_channels": (p.subscription or {}).get("channels") or [],
        "claim_steps": claims.get("steps") or [],
        "claim_documents": claim_docs,
        "price_published": bool((p.pricing or {}).get("published")),
    })
    return data


def agency_data(a):
    return {
        "id": a.code, "name": a.name, "company_id": a.company.code, "company_name": a.company.name,
        "agency_type": a.agency_type, "address": a.address, "locality": a.locality, "governorate": a.governorate,
        "phones": phones(a.phones), "email": a.email, "latitude": a.latitude, "longitude": a.longitude,
        "approx_latitude": a.approx_latitude, "approx_longitude": a.approx_longitude,
        "location_precision": a.location_precision, "distance_km": getattr(a, "distance_km", None),
        "map_url": services.osm_map_url(a), "status": a.status, "source_url": a.source_url,
    }


class ReferenceValuesTool(APIView):
    @extend_schema(summary="get_reference_values", operation_id="get_reference_values", tags=TAGS, responses=OpenApiTypes.OBJECT)
    @envelope
    def get(self, request):
        return ok(services.reference_values())


class SearchProductsTool(APIView):
    @extend_schema(
        summary="search_products", operation_id="search_products", tags=TAGS, responses=OpenApiTypes.OBJECT,
        parameters=[
            OpenApiParameter("query", OpenApiTypes.STR, examples=[OpenApiExample("santé", value="assurance santé")]),
            OpenApiParameter("category", OpenApiTypes.STR, enum=[c.value for c in Category]),
            OpenApiParameter("company_id", OpenApiTypes.STR),
            OpenApiParameter("segment", OpenApiTypes.STR, enum=[s.value for s in Segment]),
            OpenApiParameter("microinsurance", OpenApiTypes.BOOL),
            OpenApiParameter("kashy", OpenApiTypes.BOOL, description="true : assurances qui peuvent couvrir un microcrédit Kashy"),
            OpenApiParameter("limit", OpenApiTypes.INT, description="1 à 20, 5 par défaut"),
        ],
    )
    @envelope
    def get(self, request):
        q = request.query_params
        qs = services.products_queryset()
        if q.get("category"):
            if q["category"] not in Category.values:
                raise ValidationError({"category": f"Valeur inconnue. Valeurs : {', '.join(Category.values)}"})
            qs = qs.filter(category=q["category"])
        if q.get("company_id"):
            qs = qs.filter(company__code=q["company_id"])
        if q.get("segment"):
            if q["segment"] not in Segment.values:
                raise ValidationError({"segment": f"Valeur inconnue. Valeurs : {', '.join(Segment.values)}"})
            qs = qs.filter(segments__contains=[q["segment"]])
        micro = to_bool(q.get("microinsurance"))
        if micro is not None:
            qs = qs.filter(is_microinsurance=micro)
        kashy = to_bool(q.get("kashy"))
        if kashy is not None:
            qs = qs.filter(kashy_q()) if kashy else qs.exclude(kashy_q())
        qs = services.search_products(qs, q.get("query"))
        limit = to_int(q.get("limit"), 5, 1, 20)
        total = qs.count()
        return ok({"total": total, "results": [product_summary(p) for p in qs[:limit]]})


class GetProductTool(APIView):
    @extend_schema(summary="get_product", operation_id="get_product", tags=TAGS, responses=OpenApiTypes.OBJECT)
    @envelope
    def get(self, request, product_id):
        p = services.products_queryset().prefetch_related("variants").filter(code=product_id).first()
        if p is None:
            raise Http404(f"Produit {product_id} introuvable.")
        return ok(product_details(p))


class CompareProductsTool(APIView):
    @extend_schema(summary="compare_products", operation_id="compare_products", tags=TAGS, request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT,
                   examples=[OpenApiExample("Deux produits", request_only=True, value={"product_ids": [
                       "pr-biat-assurance-auto-particuliers", "pr-biat-multirisque-habitation"]})])
    @envelope
    def post(self, request):
        ids = request.data.get("product_ids")
        if not isinstance(ids, list):
            raise ValidationError({"product_ids": "Liste de 2 ou 3 identifiants attendue."})
        products = load_products_for_compare([str(i) for i in ids])
        return ok({"products": [product_details(p) for p in products],
                   "differences": services.compare_products(products)})


class RecommendTool(APIView):
    @extend_schema(summary="recommend_products", operation_id="recommend_products", tags=TAGS, request=RecommendationRequestSerializer, responses=OpenApiTypes.OBJECT)
    @envelope
    def post(self, request):
        s = RecommendationRequestSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        result = run_recommendation(s.validated_data, channel="chatbot")
        return ok({
            "client": result["client"],
            "recommendations": result["recommendations"],
            "eligible_count": result["eligible_count"],
            "excluded_count": result["excluded_count"],
            "excluded_reasons": result["excluded_reasons"],
        })


class FindAgenciesTool(APIView):
    @extend_schema(
        summary="find_agencies", operation_id="find_agencies", tags=TAGS, responses=OpenApiTypes.OBJECT,
        parameters=[OpenApiParameter(n, t) for n, t in (
            ("governorate", OpenApiTypes.STR), ("company_id", OpenApiTypes.STR), ("agency_type", OpenApiTypes.STR),
            ("latitude", OpenApiTypes.NUMBER), ("longitude", OpenApiTypes.NUMBER), ("limit", OpenApiTypes.INT))],
    )
    @envelope
    def get(self, request):
        q = request.query_params
        qs = Agency.objects.select_related("company")
        if q.get("governorate"):
            from matching.engine import normalize_governorate
            qs = qs.filter(governorate=normalize_governorate(q["governorate"]))
        if q.get("company_id"):
            qs = qs.filter(company__code=q["company_id"])
        if q.get("agency_type"):
            qs = qs.filter(agency_type=q["agency_type"])
        limit = to_int(q.get("limit"), 5, 1, 20)
        lat, lng = q.get("latitude"), q.get("longitude")
        if lat not in (None, "") or lng not in (None, ""):
            try:
                lat, lng = float(lat), float(lng)
            except (TypeError, ValueError):
                raise ValidationError({"latitude": "latitude et longitude doivent être données ensemble, en nombres."})
            agencies = services.nearest_agencies(lat, lng, qs, limit)
            total = qs.exclude(location_precision=Agency.Precision.NONE).count()
        else:
            qs = qs.order_by(F("company__ftusa_order").asc(nulls_last=True), "company__name", "name")
            total = qs.count()
            agencies = list(qs[:limit])
        return ok({"total": total, "results": [agency_data(a) for a in agencies]})


class GetCompanyTool(APIView):
    @extend_schema(summary="get_company", operation_id="get_company", tags=TAGS, responses=OpenApiTypes.OBJECT)
    @envelope
    def get(self, request, company_id):
        c = services.companies_queryset().filter(code=company_id).first()
        if c is None:
            raise Http404(f"Compagnie {company_id} introuvable.")
        return ok({
            "id": c.code, "name": c.name, "type": c.activity_published,
            "provider_type": (c.raw or {}).get("provider_type") or "insurer", "head_office": c.head_office_address,
            "governorate": c.governorate, "phones": phones(c.phones), "email": c.email, "website": c.website,
            "products_status": c.products_status, "not_listed_reason": c.not_listed_reason,
            "product_count": c.product_count, "agency_count": c.agency_count, "status": c.status, "source_url": c.source_url,
        })


class GetOrCreateClientTool(APIView):
    @extend_schema(summary="get_or_create_client", operation_id="get_or_create_client", tags=TAGS, request=OpenApiTypes.OBJECT, responses=OpenApiTypes.OBJECT,
                   examples=[OpenApiExample("Création", request_only=True, value={
                       "phone": "20000000", "full_name": "Salah Ben Ali", "governorate": "Kairouan",
                       "activity": "agriculteur", "income_frequency": "seasonal", "consent_given": True})])
    @envelope
    def post(self, request):
        d = request.data
        if not d.get("phone"):
            raise ValidationError({"phone": "Le numéro de téléphone est obligatoire."})
        phone = normalize_phone(d["phone"])
        client = ClientProfile.objects.filter(phone=phone).first()
        created = False
        if client is None:
            if to_bool(d.get("consent_given")) is not True:
                raise ValidationError({"consent_given": "Demandez le consentement du client avant de créer son profil."})
            missing = [f for f in ("full_name", "governorate", "activity", "income_frequency") if not d.get(f)]
            if missing:
                raise ValidationError({"missing_fields": f"Profil inexistant : il faut {', '.join(missing)} pour le créer."})
            s = ClientProfileSerializer(data={
                "phone": phone, "full_name": d["full_name"], "region": d["governorate"], "activity": d["activity"],
                "income_frequency": d["income_frequency"], "monthly_income": d.get("monthly_income"),
                "consent_given": True,
            })
            s.is_valid(raise_exception=True)
            client = s.save()
            created = True
        return ok({
            "phone": client.phone, "full_name": client.full_name, "governorate": client.region,
            "activity": client.activity, "income_frequency": client.income_frequency, "created": created,
        }, status=201 if created else 200)


class CreateContactRequestTool(APIView):
    @extend_schema(summary="create_contact_request", operation_id="create_contact_request", tags=TAGS, request=ContactRequestCreateSerializer, responses=OpenApiTypes.OBJECT)
    @envelope
    def post(self, request):
        s = ContactRequestCreateSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        obj = s.save()
        data = ContactRequestSerializer(obj).data
        return ok({"request_id": obj.pk, "status": obj.status, "message_for_client": data["message_for_client"]}, status=201)
