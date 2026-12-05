"""Import des fichiers JSON de data/assurance/ dans la base.

Utilise par les commandes seed_catalogue (import) et verify_catalogue
(controle valeur par valeur). Import idempotent : chaque enregistrement est
cree ou mis a jour d'apres son identifiant JSON.
"""
import json
import unicodedata
from pathlib import Path

from django.conf import settings
from django.db import transaction

from .models import Agency, Company, Intermediary, Product, ProductVariant, Segment, SourceCheck

DEFAULT_DATA_DIR = Path(settings.BASE_DIR).parent / "data" / "assurance"
# Ajouts verifies (organismes de microfinance, mutuelles, nouveaux produits) : meme format, charges en plus.
ADDITIONS_DIR_NAME = "ajouts"
GEOCODE_CACHE_NAME = "geocode_cache.json"
FILES = ["companies", "products", "agencies", "intermediaries", "source_checks"]


def strip_accents(text):
    return "".join(c for c in unicodedata.normalize("NFD", text or "") if unicodedata.category(c) != "Mn").lower()


SEGMENT_KEYWORDS = [
    (Segment.PARTICULIERS, ("particulier",)),
    (Segment.PROFESSIONNELS, ("professionn", "artisan", "commercant", "liberale")),
    (Segment.ENTREPRISES, ("entreprise",)),
    (Segment.AGRICULTEURS, ("agricult",)),
    (Segment.ASSOCIATIONS, ("association", "corporation")),
]


def segments_from_published(published):
    """Codes de cible lus dans le libelle publie, sans rien ajouter."""
    text = strip_accents(published)
    return [code.value for code, words in SEGMENT_KEYWORDS if any(w in text for w in words)]


def load_records(data_dir, name):
    """Enregistrements du fichier principal, puis ceux du dossier ajouts/ s'il existe."""
    records = []
    for folder in (Path(data_dir), Path(data_dir) / ADDITIONS_DIR_NAME):
        path = folder / f"{name}.json"
        if path.exists():
            with path.open(encoding="utf-8") as fh:
                records.extend(json.load(fh)["records"])
    return records


def load_geocode_cache(data_dir):
    path = Path(data_dir) / GEOCODE_CACHE_NAME
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as fh:
        return json.load(fh)


def geocode_key(record):
    """Cle de geocodage : localite (ou code postal) + gouvernorat, jamais l'adresse complete."""
    locality = (record.get("locality_published") or "").strip()
    governorate = (record.get("governorate") or "").strip()
    if not locality and not governorate:
        return None
    return f"{locality}|{governorate}"


def not_listed_reason(company, product_count):
    state = (company.get("collection_state") or "").lower()
    if state.startswith("not collected"):
        return "Les conditions d'utilisation de son site interdisent la réutilisation de son contenu."
    if state.startswith("could not check"):
        return "Site officiel inaccessible (certificat de sécurité invalide)."
    if "reinsurer" in state:
        return "Réassureur : ne vend pas d'assurance au public."
    if product_count == 0:
        return "Aucun produit publié sur le site officiel consulté."
    return None


def phone_list(items):
    """Format unique {published, normalized} ; les ajouts publient parfois le numero en simple texte."""
    out = []
    for item in items or []:
        if isinstance(item, dict):
            out.append(item)
            continue
        digits = "".join(ch for ch in str(item) if ch.isdigit())
        if digits.startswith("216") and len(digits) == 11:
            digits = digits[3:]
        out.append({"published": item, "normalized": f"+216{digits}" if len(digits) == 8 else None})
    return out


TRACE = ("sources", "conflicts", "notes", "missing_fields", "status")


def trace_fields(rec):
    data = {k: rec.get(k) if rec.get(k) is not None else ([] if k != "status" else None) for k in TRACE}
    data["raw"] = rec
    return data


def company_fields(rec, product_count):
    reason = not_listed_reason(rec, product_count)
    return {
        "ftusa_order": rec.get("ftusa_order"),
        "name": rec.get("name_published") or rec.get("name_normalized") or rec["id"],
        "name_normalized": rec.get("name_normalized") or "",
        "legal_name": rec.get("legal_name"),
        "legal_form": rec.get("legal_form"),
        "head_office_address": rec.get("head_office_address"),
        "governorate": rec.get("governorate"),
        "phones": phone_list(rec.get("phones")),
        "fax": rec.get("fax") or [],
        "email": rec.get("email"),
        "website": rec.get("website"),
        "activity_published": rec.get("activity_published"),
        "collection_state": rec.get("collection_state") or "",
        "terms_check": rec.get("terms_check"),
        "products_status": Company.ProductsStatus.NOT_LISTED if reason else Company.ProductsStatus.LISTED,
        "not_listed_reason": reason,
        **trace_fields(rec),
    }


def product_fields(rec, companies):
    eligibility = rec.get("eligibility")
    return {
        "company": companies[rec["company_id"]],
        "name": rec["name"],
        "name_normalized": rec.get("name_normalized") or "",
        "category": rec.get("category") or "other",
        "subcategory_published": rec.get("subcategory_published"),
        "segment_published": rec.get("segment") or "",
        "segments": segments_from_published(rec.get("segment")),
        "is_microinsurance": bool(rec.get("is_microinsurance")),
        "is_takaful": bool(rec.get("is_takaful")),
        "description": rec.get("description"),
        "coverages": rec.get("coverages") or [],
        "optional_coverages": rec.get("optional_coverages") or [],
        "exclusions": rec.get("exclusions"),
        "eligibility": eligibility if isinstance(eligibility, str) or eligibility is None else json.dumps(eligibility, ensure_ascii=False),
        "subscription_documents": rec.get("subscription_documents") or [],
        "subscription": rec.get("subscription") or {},
        "pricing": rec.get("pricing") or {},
        "claims": rec.get("claims"),
        "advantages_published": rec.get("advantages_published") or [],
        "other_sections_published": rec.get("other_sections_published"),
        "documents_pdf": rec.get("documents_pdf"),
        **trace_fields(rec),
    }


def located_fields(rec):
    return {
        "name": rec["name"],
        "name_normalized": rec.get("name_normalized") or "",
        "address": rec.get("address"),
        "postal_code": rec.get("postal_code"),
        "locality": rec.get("locality_published"),
        "governorate": rec.get("governorate"),
        "governorate_source": rec.get("governorate_source"),
        "phones": phone_list(rec.get("phones")),
        "fax": rec.get("fax") or [],
        "email": rec.get("email"),
        **trace_fields(rec),
    }


def agency_fields(rec, companies, geocode):
    data = {
        "company": companies[rec["company_id"]],
        "agency_type": rec.get("agency_type") or "agence",
        "agency_type_published": rec.get("agency_type_published"),
        "latitude": rec.get("latitude"),
        "longitude": rec.get("longitude"),
        "approx_latitude": None,
        "approx_longitude": None,
        "detail_url": rec.get("detail_url"),
        "opening_hours_published": rec.get("opening_hours_published"),
        **located_fields(rec),
    }
    if data["latitude"] is not None and data["longitude"] is not None:
        data["location_precision"] = Agency.Precision.EXACT
        data["location_source"] = "site officiel"
    else:
        key = geocode_key(rec)
        hit = geocode.get(key) if key else None
        if hit and hit.get("lat") is not None:
            data["approx_latitude"] = float(hit["lat"])
            data["approx_longitude"] = float(hit["lon"])
            data["location_precision"] = Agency.Precision.LOCALITY
            data["location_source"] = "nominatim (OpenStreetMap), localité uniquement"
        else:
            data["location_precision"] = Agency.Precision.NONE
            data["location_source"] = None
    return data


@transaction.atomic
def import_all(data_dir=DEFAULT_DATA_DIR, stdout=None):
    data_dir = Path(data_dir)
    records = {name: load_records(data_dir, name) for name in FILES}
    geocode = load_geocode_cache(data_dir)

    counts = {}
    for p in records["products"]:
        counts[p["company_id"]] = counts.get(p["company_id"], 0) + 1

    companies = {}
    for rec in records["companies"]:
        obj, _ = Company.objects.update_or_create(code=rec["id"], defaults=company_fields(rec, counts.get(rec["id"], 0)))
        companies[rec["id"]] = obj

    product_ids = []
    for rec in records["products"]:
        product, _ = Product.objects.update_or_create(code=rec["id"], defaults=product_fields(rec, companies))
        product_ids.append(product.pk)
        product.variants.all().delete()
        ProductVariant.objects.bulk_create([
            ProductVariant(
                product=product, position=i, name=v.get("name") or f"Formule {i + 1}",
                coverages=v.get("coverages"),
                coverages_published=v.get("coverages_published") if isinstance(v.get("coverages_published"), str)
                else (json.dumps(v["coverages_published"], ensure_ascii=False) if v.get("coverages_published") else None),
                raw=v,
            )
            for i, v in enumerate(rec.get("variants") or [])
        ])

    agency_codes = []
    for rec in records["agencies"]:
        Agency.objects.update_or_create(code=rec["id"], defaults=agency_fields(rec, companies, geocode))
        agency_codes.append(rec["id"])

    inter_codes = []
    for rec in records["intermediaries"]:
        obj, _ = Intermediary.objects.update_or_create(
            code=rec["id"],
            defaults={
                "company": companies.get(rec.get("company_id")),
                "intermediary_type": rec.get("intermediary_type") or "courtier",
                "intermediary_type_published": rec.get("intermediary_type_published"),
                **located_fields(rec),
            },
        )
        obj.linked_companies.set([companies[c] for c in rec.get("linked_company_ids") or [] if c in companies])
        inter_codes.append(rec["id"])

    SourceCheck.objects.all().delete()
    SourceCheck.objects.bulk_create([
        SourceCheck(
            url=s["url"], result=s.get("result") or "", detail=s.get("detail") or "",
            consulted_on=s.get("consulted_on") or "", clause_published=s.get("clause_published"),
            reuse_permission=s.get("reuse_permission"), raw=s,
        )
        for s in records["source_checks"]
    ])

    # Les enregistrements retires des fichiers sont retires de la base.
    removed = {
        "products": Product.objects.exclude(code__in=[r["id"] for r in records["products"]]).delete()[0],
        "agencies": Agency.objects.exclude(code__in=agency_codes).delete()[0],
        "intermediaries": Intermediary.objects.exclude(code__in=inter_codes).delete()[0],
    }
    Company.objects.exclude(code__in=list(companies)).delete()

    summary = {
        "companies": len(companies),
        "products": len(records["products"]),
        "variants": ProductVariant.objects.count(),
        "agencies": len(agency_codes),
        "intermediaries": len(inter_codes),
        "source_checks": len(records["source_checks"]),
        "geocoded_localities_in_cache": len(geocode),
        "removed": removed,
    }
    return summary


def verify_all(data_dir=DEFAULT_DATA_DIR):
    """Compare la base aux fichiers JSON. Renvoie la liste des differences (vide = identique)."""
    data_dir = Path(data_dir)
    diffs = []
    models = {"companies": Company, "products": Product, "agencies": Agency, "intermediaries": Intermediary}
    for name, model in models.items():
        records = load_records(data_dir, name)
        db = {o.code: o for o in model.objects.all()}
        if len(db) != len(records):
            diffs.append(f"{name}: {len(db)} en base, {len(records)} dans le fichier")
        for rec in records:
            obj = db.get(rec["id"])
            if obj is None:
                diffs.append(f"{name}: {rec['id']} absent de la base")
                continue
            if obj.raw != rec:
                diffs.append(f"{name}: {rec['id']} differe du fichier")
            checks = {"status": rec.get("status")}
            if name != "companies":
                checks["name"] = rec.get("name")
            if name == "agencies":
                checks.update(latitude=rec.get("latitude"), longitude=rec.get("longitude"),
                              governorate=rec.get("governorate"), address=rec.get("address"))
            if name == "products":
                checks.update(category=rec.get("category"), description=rec.get("description"))
            for field, expected in checks.items():
                if getattr(obj, field) != expected:
                    diffs.append(f"{name}: {rec['id']}.{field} = {getattr(obj, field)!r}, attendu {expected!r}")
        if name == "products":
            for rec in records:
                obj = db.get(rec["id"])
                if obj and [v.raw for v in obj.variants.all()] != (rec.get("variants") or []):
                    diffs.append(f"products: {rec['id']} formules differentes")
    checks = load_records(data_dir, "source_checks")
    if SourceCheck.objects.count() != len(checks):
        diffs.append("source_checks: nombre different")
    return diffs
