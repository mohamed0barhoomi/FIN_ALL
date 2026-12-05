from rest_framework import serializers

from accounts.models import ClientProfile
from offers.models import Category, Segment

FREQUENCIES = [c.value for c in ClientProfile.IncomeFrequency]


class RecommendationRequestSerializer(serializers.Serializer):
    phone = serializers.CharField(required=False, allow_blank=True, help_text="Téléphone d'un client enregistré (facultatif si le profil est donné).")
    governorate = serializers.CharField(required=False, allow_blank=True, help_text="Gouvernorat du client, ex. Kairouan.")
    activity = serializers.CharField(required=False, allow_blank=True, help_text="Activité en texte libre, ex. agriculteur.")
    income_frequency = serializers.ChoiceField(choices=FREQUENCIES, required=False)
    monthly_income = serializers.DecimalField(max_digits=12, decimal_places=3, required=False, min_value=0)
    category = serializers.ChoiceField(choices=Category.choices, required=False, help_text="Type d'assurance recherché.")
    segment = serializers.ChoiceField(choices=Segment.choices, required=False, help_text="Cible déclarée (prioritaire sur l'activité).")
    age = serializers.IntegerField(required=False, min_value=0, max_value=120)
    need = serializers.CharField(required=False, allow_blank=True, help_text="Besoin en texte libre, renvoyé tel quel.")
    microinsurance = serializers.BooleanField(required=False, default=False, help_text="true : micro-assurance uniquement.")
    limit = serializers.IntegerField(required=False, min_value=1, max_value=20, default=5)


class ScoreLineSerializer(serializers.Serializer):
    criterion = serializers.CharField()
    points = serializers.IntegerField()


class RecommendationItemSerializer(serializers.Serializer):
    product_id = serializers.CharField()
    name = serializers.CharField()
    company_id = serializers.CharField()
    company_name = serializers.CharField()
    category = serializers.CharField()
    category_label = serializers.CharField()
    is_microinsurance = serializers.BooleanField()
    kashy_compatible = serializers.BooleanField()
    score = serializers.IntegerField()
    score_breakdown = ScoreLineSerializer(many=True)
    reasons = serializers.ListField(child=serializers.CharField())
    to_verify = serializers.ListField(child=serializers.CharField())
    local_agencies = serializers.IntegerField()
    status = serializers.CharField()
    source_url = serializers.CharField(allow_null=True)
