"""Logique partagee entre l'API publique et les outils du chatbot."""
import math

from django.db.models import F, Count, Q

from .models import GOVERNORATES, Agency, AgencyType, Category, Company, Product, Segment, Status

EARTH_RADIUS_KM = 6371.0


def haversine_km(lat1, lon1, lat2, lon2):
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_KM * math.asin(math.sqrt(a))


def nearest_agencies(lat, lon, queryset=None, limit=10):
    """Agences triees par distance. Utilise la position publiee, sinon la position approximative."""
    queryset = (queryset if queryset is not None else Agency.objects.all()).exclude(
        location_precision=Agency.Precision.NONE
    ).select_related("company")
    ranked = []
    for agency in queryset:
        d = haversine_km(lat, lon, agency.map_latitude, agency.map_longitude)
        ranked.append((d, agency))
    ranked.sort(key=lambda x: (x[0], x[1].name))
    result = []
    for d, agency in ranked[:limit]:
        agency.distance_km = round(d, 2)
        result.append(agency)
    return result


def osm_map_url(agency):
    lat, lon = agency.map_latitude, agency.map_longitude
    if lat is None or lon is None:
        return None
    return f"https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=17/{lat}/{lon}"


def osm_directions_url(agency):
    lat, lon = agency.map_latitude, agency.map_longitude
    if lat is None or lon is None:
        return None
    return f"https://www.openstreetmap.org/directions?to={lat}%2C{lon}"


def companies_queryset():
    return Company.objects.annotate(
        product_count=Count("products", distinct=True),
        agency_count=Count("agencies", distinct=True),
    ).order_by(F("ftusa_order").asc(nulls_last=True), "name")


def products_queryset():
    return Product.objects.select_related("company").annotate(variant_count=Count("variants")).order_by(
        F("company__ftusa_order").asc(nulls_last=True), "company__name", "name"
    )


def search_products(queryset, text):
    for word in (text or "").split():
        queryset = queryset.filter(
            Q(name__icontains=word) | Q(description__icontains=word) | Q(company__name__icontains=word)
            | Q(subcategory_published__icontains=word)
        )
    return queryset


def reference_values():
    used_types = set(Agency.objects.values_list("agency_type", flat=True))
    type_labels = dict(AgencyType.choices)
    return {
        "categories": [{"code": c.value, "label": c.label} for c in Category],
        "segments": [{"code": s.value, "label": s.label} for s in Segment],
        "governorates": GOVERNORATES,
        "agency_types": [{"code": t, "label": type_labels.get(t, t)} for t in sorted(used_types)],
        "statuses": [{"code": s.value, "label": s.label} for s in Status],
        "income_frequencies": [
            {"code": "weekly", "label": "Hebdomadaire"}, {"code": "monthly", "label": "Mensuel"},
            {"code": "seasonal", "label": "Saisonnier"}, {"code": "irregular", "label": "Irrégulier"},
        ],
        "companies": [{"code": c.code, "label": c.name, "products_status": c.products_status}
                      for c in Company.objects.order_by(F("ftusa_order").asc(nulls_last=True), "name")],
    }


COMPARE_FIELDS = [
    ("company", "Compagnie", lambda p: p.company.name),
    ("category", "Catégorie", lambda p: p.get_category_display()),
    ("segments", "Cibles", lambda p: ", ".join(p.segments) or None),
    ("is_microinsurance", "Micro-assurance", lambda p: p.is_microinsurance),
    ("is_takaful", "Takaful", lambda p: p.is_takaful),
    ("coverage_count", "Nombre de garanties publiées", lambda p: len(p.coverages) or None),
    ("variants", "Formules", lambda p: ", ".join(v.name for v in p.variants.all()) or None),
    ("eligibility", "Éligibilité", lambda p: p.eligibility),
    ("exclusions", "Exclusions publiées", lambda p: bool(p.exclusions)),
    ("subscription_documents", "Pièces à fournir", lambda p: ", ".join(p.subscription_documents) or None),
    ("subscription_channels", "Où souscrire", lambda p: ", ".join(p.subscription.get("channels") or []) or None),
    ("claims", "Procédure sinistre publiée", lambda p: bool(p.claims)),
    ("pricing", "Tarif publié", lambda p: bool((p.pricing or {}).get("published"))),
    ("status", "Statut des données", lambda p: p.get_status_display()),
]


def compare_products(products):
    differences = []
    for key, label, getter in COMPARE_FIELDS:
        values = {p.code: getter(p) for p in products}
        differences.append({
            "field": key, "label": label, "values_by_product": values,
            "differs": len({str(v) for v in values.values()}) > 1,
        })
    return differences
