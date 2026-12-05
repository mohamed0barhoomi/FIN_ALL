from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiExample, extend_schema
from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import ClientProfile, normalize_phone
from claims.models import DemoClaim

from .models import DEMO_LABEL
from .serializers import (
    ClientSpaceSerializer, ContactRequestCreateSerializer, ContactRequestSerializer, DemoClaimCreateSerializer,
    DemoClaimSerializer,
)


class ContactRequestCreateView(APIView):
    @extend_schema(
        summary="Demander à être contacté", tags=["contact et démo"],
        description="Enregistre une demande de contact sur la plateforme (elle n'est pas envoyée à l'assureur). Consentement obligatoire.",
        request=ContactRequestCreateSerializer, responses={201: ContactRequestSerializer},
        examples=[OpenApiExample("Demande", request_only=True, value={
            "phone": "20000000", "product_id": "pr-biat-assurance-auto-particuliers",
            "preferred_time": "matin", "message": "Je voudrais un devis.", "consent_given": True})],
    )
    def post(self, request):
        serializer = ContactRequestCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        obj = serializer.save()
        return Response(ContactRequestSerializer(obj).data, status=status.HTTP_201_CREATED)


def client_space(client):
    contracts = client.demo_contracts.select_related("product__company").prefetch_related("claims")
    notifications = client.notifications.all()[:50]
    return {
        "profile": client,
        "contact_requests": client.contact_requests.select_related("product__company", "agency"),
        "demo_contracts": contracts,
        "notifications": notifications,
        "unread_notifications": client.notifications.filter(is_read=False).count(),
        "demo_label": DEMO_LABEL,
    }


class ClientSpaceView(APIView):
    @extend_schema(summary="Espace client", tags=["contact et démo"], responses=ClientSpaceSerializer,
                   description="Profil, demandes de contact, contrats et sinistres de démonstration, notifications.")
    def get(self, request, phone):
        client = get_object_or_404(ClientProfile, phone=normalize_phone(phone))
        return Response(ClientSpaceSerializer(client_space(client), context={"request": request}).data)


class MarkNotificationsReadView(APIView):
    @extend_schema(summary="Marquer les notifications comme lues", tags=["contact et démo"], request=None, responses={200: None})
    def post(self, request, phone):
        client = get_object_or_404(ClientProfile, phone=normalize_phone(phone))
        n = client.notifications.filter(is_read=False).update(is_read=True)
        return Response({"marked_read": n})


class DemoClaimCreateView(APIView):
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    @extend_schema(summary="Déclarer un sinistre (démo)", tags=["contact et démo"],
                   request={"multipart/form-data": DemoClaimCreateSerializer}, responses={201: DemoClaimSerializer},
                   description="Déclaration sur un contrat de démonstration. " + DEMO_LABEL + ".")
    def post(self, request):
        serializer = DemoClaimCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        d = serializer.validated_data
        claim = DemoClaim.objects.create(
            contract=d["contract"], claim_type=d["claim_type"], incident_date=d["incident_date"],
            description=d["description"], photo=d.get("photo"),
        )
        return Response(DemoClaimSerializer(claim, context={"request": request}).data, status=status.HTTP_201_CREATED)
