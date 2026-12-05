from django.db.models import F
from django.shortcuts import get_object_or_404
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiExample, OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import filters, generics, viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from . import services
from .filters import AgencyFilter, IntermediaryFilter, ProductFilter
from .models import Agency, Intermediary, Product, SourceCheck
from .serializers import (
    AgencyMapSerializer, AgencySerializer, CompanyDetailSerializer, CompanyListSerializer,
    IntermediarySerializer, ProductDetailSerializer, ProductListSerializer, SourceCheckSerializer,
)


class FlexiblePagination(PageNumberPagination):
    page_size = 20
    page_size_query_param = "page_size"
    max_page_size = 100


SEARCH_PARAM = OpenApiParameter(
    "search", OpenApiTypes.STR, description="Recherche texte (nom, description, compagnie). Tous les mots doivent apparaître.",
    examples=[OpenApiExample("Santé", value="santé"), OpenApiExample("Auto", value="automobile")],
)


@extend_schema_view(
    list=extend_schema(summary="Lister les compagnies d'assurance", tags=["catalogue"],
                       description="Les 24 compagnies de la FTUSA, avec leur nombre de produits et d'agences, et si leurs produits sont référencés."),
    retrieve=extend_schema(summary="Détail d'une compagnie", tags=["catalogue"]),
)
class CompanyViewSet(viewsets.ReadOnlyModelViewSet):
    lookup_field = "code"
    lookup_url_kwarg = "id"
    pagination_class = FlexiblePagination

    def get_queryset(self):
        return services.companies_queryset()

    def get_serializer_class(self):
        return CompanyDetailSerializer if self.action == "retrieve" else CompanyListSerializer


class ProductSearchFilter(filters.BaseFilterBackend):
    def filter_queryset(self, request, queryset, view):
        return services.search_products(queryset, request.query_params.get("search"))


@extend_schema_view(
    list=extend_schema(
        summary="Lister les produits d'assurance", tags=["catalogue"],
        description="Produits d'assurance et de micro-assurance, 20 par page (page_size jusqu'à 100). Aucun prix : aucune compagnie ne publie ses tarifs.",
        parameters=[SEARCH_PARAM, OpenApiParameter("page_size", OpenApiTypes.INT)],
    ),
    retrieve=extend_schema(summary="Détail d'un produit", tags=["catalogue"],
                           description="Garanties, formules, exclusions, éligibilité, pièces, souscription, sinistres, sources."),
)
class ProductViewSet(viewsets.ReadOnlyModelViewSet):
    lookup_field = "code"
    lookup_url_kwarg = "id"
    lookup_value_regex = "[^/]+"
    pagination_class = FlexiblePagination
    filter_backends = [DjangoFilterBackend, ProductSearchFilter]
    filterset_class = ProductFilter

    def get_queryset(self):
        qs = services.products_queryset()
        if self.action == "retrieve":
            qs = qs.prefetch_related("variants")
        return qs

    def get_serializer_class(self):
        return ProductDetailSerializer if self.action == "retrieve" else ProductListSerializer


class CompareView(APIView):
    @extend_schema(
        summary="Comparer 2 à 3 produits", tags=["catalogue"],
        parameters=[OpenApiParameter("ids", OpenApiTypes.STR, required=True,
                                     description="Identifiants séparés par des virgules.",
                                     examples=[OpenApiExample("Deux produits", value="pr-biat-assurance-auto-particuliers,pr-biat-multirisque-habitation")])],
        responses=OpenApiTypes.OBJECT,
    )
    def get(self, request):
        ids = [i.strip() for i in request.query_params.get("ids", "").split(",") if i.strip()]
        products = load_products_for_compare(ids)
        return Response({
            "products": ProductDetailSerializer(products, many=True).data,
            "differences": services.compare_products(products),
        })


def load_products_for_compare(ids):
    if not 2 <= len(ids) <= 3 or len(set(ids)) != len(ids):
        raise ValidationError({"ids": "Donnez 2 ou 3 identifiants de produits différents."})
    found = {p.code: p for p in services.products_queryset().prefetch_related("variants").filter(code__in=ids)}
    missing = [i for i in ids if i not in found]
    if missing:
        raise ValidationError({"ids": f"Produit(s) introuvable(s) : {', '.join(missing)}"})
    return [found[i] for i in ids]


class AgencySearchFilter(filters.SearchFilter):
    pass


@extend_schema_view(
    list=extend_schema(summary="Lister les agences", tags=["agences"],
                       description="Agences et points de vente, 20 par page. Filtres : compagnie, gouvernorat, type, statut, précision de la position."),
    retrieve=extend_schema(summary="Détail d'une agence", tags=["agences"]),
)
class AgencyViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AgencySerializer
    lookup_field = "code"
    lookup_url_kwarg = "id"
    lookup_value_regex = "[^/]+"
    pagination_class = FlexiblePagination
    filter_backends = [DjangoFilterBackend, AgencySearchFilter]
    filterset_class = AgencyFilter
    search_fields = ["name", "address", "locality", "company__name"]

    def get_queryset(self):
        return Agency.objects.select_related("company").order_by(F("company__ftusa_order").asc(nulls_last=True), "company__name", "governorate", "name")


class AgencyMapView(generics.ListAPIView):
    """Toutes les agences placées sur la carte, en format compact, sans pagination."""

    serializer_class = AgencyMapSerializer
    pagination_class = None
    filter_backends = [DjangoFilterBackend]
    filterset_class = AgencyFilter

    @extend_schema(summary="Agences pour la carte", tags=["agences"])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        return Agency.objects.select_related("company").exclude(location_precision=Agency.Precision.NONE)


class NearestAgenciesView(APIView):
    @extend_schema(
        summary="Agences les plus proches", tags=["agences"],
        parameters=[
            OpenApiParameter("lat", OpenApiTypes.NUMBER, required=True, examples=[OpenApiExample("Sousse", value=35.8256)]),
            OpenApiParameter("lng", OpenApiTypes.NUMBER, required=True, examples=[OpenApiExample("Sousse", value=10.6369)]),
            OpenApiParameter("company", OpenApiTypes.STR), OpenApiParameter("type", OpenApiTypes.STR),
            OpenApiParameter("limit", OpenApiTypes.INT, description="1 à 50, 10 par défaut."),
        ],
        responses=AgencySerializer(many=True),
    )
    def get(self, request):
        try:
            lat, lng = float(request.query_params["lat"]), float(request.query_params["lng"])
        except (KeyError, ValueError):
            raise ValidationError({"lat": "lat et lng sont obligatoires et numériques."})
        try:
            limit = max(1, min(50, int(request.query_params.get("limit", 10))))
        except ValueError:
            limit = 10
        qs = AgencyFilter(request.query_params, queryset=Agency.objects.all()).qs
        agencies = services.nearest_agencies(lat, lng, qs, limit)
        data = AgencySerializer(agencies, many=True).data
        for row, agency in zip(data, agencies):
            row["distance_km"] = agency.distance_km
        return Response(data)


@extend_schema_view(list=extend_schema(summary="Lister les intermédiaires (courtiers)", tags=["catalogue"]))
class IntermediaryViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = IntermediarySerializer
    lookup_field = "code"
    lookup_url_kwarg = "id"
    pagination_class = FlexiblePagination
    filter_backends = [DjangoFilterBackend]
    filterset_class = IntermediaryFilter

    def get_queryset(self):
        return Intermediary.objects.select_related("company").prefetch_related("linked_companies").order_by("name")


@extend_schema_view(list=extend_schema(summary="Vérifications des sources", tags=["sources"]))
class SourceCheckListView(generics.ListAPIView):
    serializer_class = SourceCheckSerializer
    pagination_class = None
    queryset = SourceCheck.objects.all()


class ReferenceValuesView(APIView):
    @extend_schema(summary="Valeurs de référence", tags=["catalogue"], responses=OpenApiTypes.OBJECT,
                   description="Catégories, cibles, gouvernorats, types d'agence, statuts et compagnies acceptés par les filtres.")
    def get(self, request):
        return Response(services.reference_values())
