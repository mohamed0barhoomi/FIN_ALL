from rest_framework import serializers

from .models import EligibilityRule, Offer, Provider


class ProviderSerializer(serializers.ModelSerializer):
    offer_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = Provider
        fields = ["slug", "name", "kind", "website", "is_active", "offer_count"]


class ProviderSummarySerializer(serializers.ModelSerializer):
    class Meta:
        model = Provider
        fields = ["slug", "name", "kind"]


class EligibilityRuleSerializer(serializers.ModelSerializer):
    class Meta:
        model = EligibilityRule
        fields = ["criterion", "operator", "value", "label", "is_mandatory"]


class OfferListSerializer(serializers.ModelSerializer):
    provider = ProviderSummarySerializer(read_only=True)

    class Meta:
        model = Offer
        fields = [
            "slug", "name", "offer_type", "provider", "description",
            "amount_min", "amount_max", "max_duration_months", "cost", "coverage",
            "target_audiences", "status", "source_type", "source_url", "checked_on",
        ]


class OfferDetailSerializer(serializers.ModelSerializer):
    provider = ProviderSerializer(read_only=True)
    rules = EligibilityRuleSerializer(many=True, read_only=True)

    class Meta:
        model = Offer
        fields = [
            "slug", "name", "offer_type", "provider", "description",
            "amount_min", "amount_max", "max_duration_months", "grace_period", "cost", "coverage",
            "target_audiences", "conditions", "required_documents", "processing_time", "rules",
            "status", "notes", "source_url", "source_type", "info_date", "checked_on", "updated_at",
        ]
