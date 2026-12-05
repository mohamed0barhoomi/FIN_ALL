from rest_framework import serializers

from accounts.models import ClientProfile, normalize_phone
from accounts.serializers import ClientProfileSerializer
from claims.models import DemoClaim
from offers.models import Agency, Product

from .models import DEMO_LABEL, ContactRequest, DemoContract, Notification


class ContactRequestCreateSerializer(serializers.Serializer):
    phone = serializers.CharField(help_text="Téléphone du client (profil existant).")
    product_id = serializers.CharField()
    agency_id = serializers.CharField(required=False, allow_blank=True, allow_null=True)
    preferred_time = serializers.CharField(required=False, allow_blank=True, max_length=100)
    message = serializers.CharField(required=False, allow_blank=True)
    consent_given = serializers.BooleanField()

    def validate(self, attrs):
        if not attrs["consent_given"]:
            raise serializers.ValidationError({"consent_given": "Le consentement du client est obligatoire pour transmettre la demande."})
        client = ClientProfile.objects.filter(phone=normalize_phone(attrs["phone"])).first()
        if client is None:
            raise serializers.ValidationError({"phone": "Aucun profil pour ce numéro : créez d'abord le profil client."})
        product = Product.objects.filter(code=attrs["product_id"]).first()
        if product is None:
            raise serializers.ValidationError({"product_id": "Produit introuvable."})
        agency = None
        if attrs.get("agency_id"):
            agency = Agency.objects.filter(code=attrs["agency_id"]).first()
            if agency is None:
                raise serializers.ValidationError({"agency_id": "Agence introuvable."})
        attrs.update(client=client, product=product, agency=agency)
        return attrs

    def create(self, validated):
        return ContactRequest.objects.create(
            client=validated["client"], product=validated["product"], agency=validated["agency"],
            preferred_time=validated.get("preferred_time") or "", message=validated.get("message") or "",
            consent_given=True,
        )


class ContactRequestSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(read_only=True)
    product_id = serializers.CharField(source="product.code")
    product_name = serializers.CharField(source="product.name")
    company_name = serializers.CharField(source="product.company.name")
    agency_id = serializers.CharField(source="agency.code", allow_null=True, default=None)
    agency_name = serializers.CharField(source="agency.name", allow_null=True, default=None)
    status_label = serializers.CharField(source="get_status_display")
    message_for_client = serializers.SerializerMethodField()

    class Meta:
        model = ContactRequest
        fields = ["id", "product_id", "product_name", "company_name", "agency_id", "agency_name",
                  "preferred_time", "message", "status", "status_label", "created_at", "message_for_client"]

    def get_message_for_client(self, obj) -> str:
        return ("Votre demande est enregistrée sur la plateforme. Elle n'est pas transmise automatiquement à "
                "l'assureur : un conseiller de la plateforme vous recontactera (démonstration).")


class DemoClaimSerializer(serializers.ModelSerializer):
    reference = serializers.CharField(read_only=True)
    contract_reference = serializers.CharField(source="contract.reference", read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    demo_label = serializers.SerializerMethodField()

    class Meta:
        model = DemoClaim
        fields = ["id", "reference", "contract_reference", "claim_type", "incident_date", "description", "photo",
                  "status", "status_label", "admin_note", "created_at", "demo_label"]

    def get_demo_label(self, obj) -> str:
        return DEMO_LABEL


class DemoContractSerializer(serializers.ModelSerializer):
    reference = serializers.CharField(read_only=True)
    product_id = serializers.CharField(source="product.code")
    product_name = serializers.CharField(source="product.name")
    company_name = serializers.CharField(source="product.company.name")
    status_label = serializers.CharField(source="get_status_display")
    claims = DemoClaimSerializer(many=True, read_only=True)
    claim_steps = serializers.SerializerMethodField()
    claim_documents = serializers.SerializerMethodField()
    demo_label = serializers.SerializerMethodField()

    class Meta:
        model = DemoContract
        fields = ["id", "reference", "product_id", "product_name", "company_name", "variant_name", "start_date",
                  "status", "status_label", "claims", "claim_steps", "claim_documents", "demo_label"]

    def get_claim_steps(self, obj) -> list[str]:
        return (obj.product.claims or {}).get("steps") or []

    def get_claim_documents(self, obj) -> list[str]:
        claims = obj.product.claims or {}
        docs = []
        for key, value in claims.items():
            if key.startswith("documents") and isinstance(value, list):
                docs.extend(value)
        return docs

    def get_demo_label(self, obj) -> str:
        return DEMO_LABEL


class NotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = ["id", "message", "kind", "object_id", "is_read", "created_at"]


class ClientSpaceSerializer(serializers.Serializer):
    profile = ClientProfileSerializer()
    contact_requests = ContactRequestSerializer(many=True)
    demo_contracts = DemoContractSerializer(many=True)
    notifications = NotificationSerializer(many=True)
    unread_notifications = serializers.IntegerField()
    demo_label = serializers.CharField()


class DemoClaimCreateSerializer(serializers.Serializer):
    phone = serializers.CharField()
    contract_id = serializers.IntegerField()
    claim_type = serializers.CharField(max_length=100)
    incident_date = serializers.DateField()
    description = serializers.CharField()
    photo = serializers.FileField(required=False, allow_null=True)

    def validate(self, attrs):
        contract = DemoContract.objects.filter(pk=attrs["contract_id"], client__phone=normalize_phone(attrs["phone"])).first()
        if contract is None:
            raise serializers.ValidationError({"contract_id": "Contrat de démonstration introuvable pour ce numéro."})
        attrs["contract"] = contract
        return attrs
