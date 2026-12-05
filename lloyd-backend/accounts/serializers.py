from rest_framework import serializers
from rest_framework.validators import UniqueValidator

from .models import ClientProfile, normalize_phone, phone_validator


class PhoneField(serializers.CharField):
    """Normalise le numero avant la validation et le controle d'unicite."""

    def to_internal_value(self, data):
        return normalize_phone(super().to_internal_value(data))


class ClientProfileSerializer(serializers.ModelSerializer):
    phone = PhoneField(
        max_length=20,
        validators=[
            phone_validator,
            UniqueValidator(queryset=ClientProfile.objects.all(), message="Un profil existe déjà pour ce numéro."),
        ],
    )

    class Meta:
        model = ClientProfile
        fields = [
            "id", "phone", "full_name", "region", "activity",
            "monthly_income", "income_frequency", "consent_given", "created_at",
        ]
        read_only_fields = ["id", "created_at"]
