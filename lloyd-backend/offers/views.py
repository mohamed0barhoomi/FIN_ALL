from django.db.models import Count
from django_filters.rest_framework import DjangoFilterBackend
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiExample, OpenApiParameter, extend_schema, extend_schema_view
from rest_framework import filters, viewsets

from .filters import OfferFilter
from .models import Offer, Provider
from .serializers import OfferDetailSerializer, OfferListSerializer, ProviderSerializer

class StableOrderingFilter(filters.OrderingFilter):
    """Ajoute un tri secondaire fixe : les ex aequo (meme montant) gardent le meme ordre d'une page a l'autre."""

    def get_ordering(self, request, queryset, view):
        # None sans parametre "ordering" valide : l'ordre par defaut du queryset est garde.
        ordering = super().get_ordering(request, queryset, view)
        return [*ordering, "provider__name", "name", "pk"] if ordering else ordering


OFFER_LIST_PARAMETERS = [
    OpenApiParameter(
        "offer_type", OpenApiTypes.STR, enum=[c.value for c in Offer.OfferType],
        description="Type d'offre : `credit`, `insurance` ou `savings`.",
        examples=[OpenApiExample("Assurances", value="insurance"), OpenApiExample("Crédits", value="credit")],
    ),
    OpenApiParameter(
        "provider", OpenApiTypes.STR,
        description="Slug de l'institution, tel que renvoyé par `/api/providers/`.",
        examples=[OpenApiExample("Enda Tamweel", value="enda-tamweel"),
                  OpenApiExample("BTS", value="bts-bank-banque-tunisienne-de-solidarite")],
    ),
    OpenApiParameter(
        "target_audience", OpenApiTypes.STR,
        description="Public visé : élément exact de `target_audiences` (sensible à l'orthographe, sans accents dans les données).",
        examples=[OpenApiExample("Femmes", value="femmes"), OpenApiExample("Rural", value="rural"),
                  OpenApiExample("Agriculteurs", value="agriculteurs")],
    ),
    OpenApiParameter(
        "amount", OpenApiTypes.NUMBER,
        description=(
            "Montant demandé en DT (0 ou plus). Renvoie les offres dont `amount_min ≤ amount ≤ amount_max`. "
            "Une borne non publiée compte comme sans limite : les offres sans montant (dont les assurances) "
            "sont incluses. Combiner avec `offer_type=credit` pour ne garder que les crédits."
        ),
        examples=[OpenApiExample("300 DT", value=300), OpenApiExample("10 000 DT", value=10000)],
    ),
    OpenApiParameter(
        "ordering", OpenApiTypes.STR, enum=["amount_min", "-amount_min", "amount_max", "-amount_max"],
        description=(
            "Tri par montant : `amount_min` (plus petit montant d'entrée d'abord), `-amount_max` (plus gros "
            "crédit d'abord)… Les offres sans montant viennent en premier en tri croissant, en dernier en décroissant."
        ),
        examples=[OpenApiExample("Plus gros crédit d'abord", value="-amount_max"),
                  OpenApiExample("Plus petit montant d'entrée d'abord", value="amount_min")],
    ),
    OpenApiParameter(
        "search", OpenApiTypes.STR,
        description="Recherche texte dans le nom et la description de l'offre (insensible à la casse).",
        examples=[OpenApiExample("Agricole", value="agricole"), OpenApiExample("Hospitalisation", value="hospitalisation")],
    ),
    OpenApiParameter(
        "page", OpenApiTypes.INT,
        description="Numéro de page (20 offres par page).",
        examples=[OpenApiExample("Page 2", value=2)],
    ),
]


@extend_schema_view(
    list=extend_schema(
        summary="Lister les institutions",
        description="Institutions du catalogue (IMF, banques, assureurs), avec leur nombre d'offres. 20 par page.",
        tags=["catalogue"],
    ),
    retrieve=extend_schema(
        summary="Détail d'une institution",
        description="Une institution, identifiée par son slug (ex. `enda-tamweel`).",
        tags=["catalogue"],
    ),
)
class ProviderViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ProviderSerializer
    lookup_field = "slug"
    queryset = Provider.objects.annotate(offer_count=Count("offers")).order_by("name")


@extend_schema_view(
    list=extend_schema(
        summary="Lister les offres",
        description=(
            "Offres du catalogue (crédit, assurance, épargne), 20 par page. "
            "Filtres combinables : type, institution, public visé, montant demandé, et recherche texte. "
            "Tri possible par montant minimum ou maximum."
        ),
        parameters=OFFER_LIST_PARAMETERS,
        tags=["catalogue"],
    ),
    retrieve=extend_schema(
        summary="Détail d'une offre",
        description=(
            "Une offre identifiée par son slug (le champ `id` du catalogue JSON), "
            "avec son institution et ses règles d'éligibilité structurées."
        ),
        tags=["catalogue"],
    ),
)
class OfferViewSet(viewsets.ReadOnlyModelViewSet):
    lookup_field = "slug"
    queryset = Offer.objects.select_related("provider").order_by("provider__name", "name")
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, StableOrderingFilter]
    filterset_class = OfferFilter
    search_fields = ["name", "description"]
    ordering_fields = ["amount_min", "amount_max"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.action == "retrieve":
            queryset = queryset.prefetch_related("rules")
        return queryset

    def get_serializer_class(self):
        return OfferDetailSerializer if self.action == "retrieve" else OfferListSerializer
