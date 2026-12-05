from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiExample, extend_schema
from rest_framework.response import Response
from rest_framework.views import APIView

from .engine import SCORING_TABLE
from .serializers import RecommendationRequestSerializer
from .service import run_recommendation

EXAMPLE = OpenApiExample(
    "Agriculteur à Kairouan cherchant une assurance agricole",
    value={"governorate": "Kairouan", "activity": "agriculteur", "income_frequency": "seasonal",
           "category": "agricultural", "age": 45, "limit": 5},
    request_only=True,
)


class RecommendationView(APIView):
    @extend_schema(
        summary="Recommander des produits d'assurance", tags=["recommandation"],
        description=(
            "Moteur à règles explicables. Exclut les produits d'une autre catégorie que celle demandée, "
            "ceux réservés à une autre cible déclarée et ceux dont la tranche d'âge publiée ne convient pas. "
            "Classe les autres avec un score détaillé par critère (voir /api/recommendations/scoring/). "
            "Une information manquante n'exclut jamais : elle est listée dans `to_verify`."
        ),
        request=RecommendationRequestSerializer, examples=[EXAMPLE], responses=OpenApiTypes.OBJECT,
    )
    def post(self, request):
        serializer = RecommendationRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(run_recommendation(serializer.validated_data, channel="web"))


class ScoringTableView(APIView):
    @extend_schema(summary="Barème de recommandation", tags=["recommandation"], responses=OpenApiTypes.OBJECT)
    def get(self, request):
        return Response({"scoring": SCORING_TABLE})
