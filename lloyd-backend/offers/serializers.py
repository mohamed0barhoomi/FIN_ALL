from rest_framework import serializers

from .kashy import is_kashy_compatible
from .models import Agency, AgencyType, Category, Company, Intermediary, Product, ProductVariant, SourceCheck

AGENCY_TYPE_LABELS = dict(AgencyType.choices)


class CompanySummarySerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="code")

    class Meta:
        model = Company
        fields = ["id", "name", "website"]


class CompanyListSerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="code")
    product_count = serializers.IntegerField(read_only=True)
    agency_count = serializers.IntegerField(read_only=True)
    source_url = serializers.CharField(read_only=True)
    provider_type = serializers.SerializerMethodField()

    class Meta:
        model = Company
        fields = [
            "id", "ftusa_order", "provider_type", "name", "legal_name", "governorate", "website", "phones", "email",
            "products_status", "not_listed_reason", "product_count", "agency_count", "status", "source_url",
        ]


    def get_provider_type(self, obj) -> str:
        """insurer (membre FTUSA) ou le type publie : microfinance, mutual, bank..."""
        return (obj.raw or {}).get("provider_type") or "insurer"


class CompanyDetailSerializer(CompanyListSerializer):
    class Meta(CompanyListSerializer.Meta):
        fields = CompanyListSerializer.Meta.fields + [
            "legal_form", "head_office_address", "fax", "activity_published", "collection_state",
            "terms_check", "sources", "conflicts", "notes", "missing_fields",
        ]


class VariantSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProductVariant
        fields = ["name", "coverages", "coverages_published", "raw"]


class ProductListSerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="code")
    company = CompanySummarySerializer(read_only=True)
    category_label = serializers.CharField(source="get_category_display", read_only=True)
    short_description = serializers.SerializerMethodField()
    variant_count = serializers.IntegerField(read_only=True)
    source_url = serializers.CharField(read_only=True)
    consulted_on = serializers.CharField(read_only=True)
    kashy_compatible = serializers.SerializerMethodField(help_text="Peut couvrir un microcrédit Kashy (voir offers/kashy.py).")

    class Meta:
        model = Product
        fields = [
            "id", "name", "company", "category", "category_label", "segments", "segment_published",
            "is_microinsurance", "is_takaful", "kashy_compatible", "short_description", "variant_count",
            "status", "source_url", "consulted_on",
        ]

    def get_kashy_compatible(self, obj) -> bool:
        return is_kashy_compatible(obj)

    def get_short_description(self, obj) -> str | None:
        text = obj.description
        if not text:
            return None
        return text if len(text) <= 220 else text[:217].rsplit(" ", 1)[0] + "…"


class ProductDetailSerializer(ProductListSerializer):
    variants = VariantSerializer(many=True, read_only=True)

    class Meta(ProductListSerializer.Meta):
        fields = ProductListSerializer.Meta.fields + [
            "description", "subcategory_published", "coverages", "optional_coverages", "variants",
            "exclusions", "eligibility", "subscription_documents", "subscription", "pricing", "claims",
            "advantages_published", "other_sections_published", "documents_pdf",
            "sources", "conflicts", "notes", "missing_fields",
        ]


class AgencySerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="code")
    company = CompanySummarySerializer(read_only=True)
    agency_type_label = serializers.SerializerMethodField()
    source_url = serializers.CharField(read_only=True)
    consulted_on = serializers.CharField(read_only=True)
    map_latitude = serializers.FloatField(read_only=True)
    map_longitude = serializers.FloatField(read_only=True)

    class Meta:
        model = Agency
        fields = [
            "id", "name", "company", "agency_type", "agency_type_label", "agency_type_published",
            "address", "postal_code", "locality", "governorate", "governorate_source",
            "phones", "fax", "email", "latitude", "longitude", "approx_latitude", "approx_longitude",
            "location_precision", "location_source", "map_latitude", "map_longitude",
            "detail_url", "opening_hours_published", "status", "source_url", "consulted_on",
            "conflicts", "missing_fields",
        ]

    def get_agency_type_label(self, obj) -> str:
        return AGENCY_TYPE_LABELS.get(obj.agency_type, obj.agency_type)


class AgencyMapSerializer(serializers.ModelSerializer):
    """Format compact pour afficher toutes les agences sur la carte."""

    id = serializers.CharField(source="code")
    company_id = serializers.CharField(source="company.code")
    company_name = serializers.CharField(source="company.name")
    lat = serializers.FloatField(source="map_latitude")
    lng = serializers.FloatField(source="map_longitude")

    class Meta:
        model = Agency
        fields = ["id", "name", "company_id", "company_name", "agency_type", "governorate", "locality",
                  "lat", "lng", "location_precision", "status"]


class IntermediarySerializer(serializers.ModelSerializer):
    id = serializers.CharField(source="code")
    company = CompanySummarySerializer(read_only=True)
    linked_companies = CompanySummarySerializer(many=True, read_only=True)
    source_url = serializers.CharField(read_only=True)

    class Meta:
        model = Intermediary
        fields = [
            "id", "name", "intermediary_type", "intermediary_type_published", "company", "linked_companies",
            "address", "postal_code", "locality", "governorate", "phones", "fax", "email",
            "status", "source_url", "missing_fields",
        ]


class SourceCheckSerializer(serializers.ModelSerializer):
    class Meta:
        model = SourceCheck
        fields = ["url", "result", "detail", "consulted_on", "clause_published", "reuse_permission"]


CATEGORY_LABELS = dict(Category.choices)
