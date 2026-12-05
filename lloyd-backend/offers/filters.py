import django_filters
from django.db.models import Q

from .models import Offer


class OfferFilter(django_filters.FilterSet):
    offer_type = django_filters.ChoiceFilter(
        choices=Offer.OfferType.choices,
        help_text="Type d'offre : credit, insurance ou savings.",
    )
    provider = django_filters.CharFilter(
        field_name="provider__slug",
        help_text="Slug de l'institution (voir /api/providers/).",
    )
    target_audience = django_filters.CharFilter(
        method="filter_target_audience",
        help_text="Public visé, valeur exacte d'un élément de target_audiences (ex. femmes, rural, agriculteurs).",
    )

    amount = django_filters.NumberFilter(
        method="filter_amount",
        min_value=0,
        help_text=(
            "Montant demandé en DT : offres dont la fourchette [amount_min, amount_max] contient ce montant. "
            "Une borne inconnue compte comme sans limite, donc les offres sans montant publié sont incluses."
        ),
    )

    class Meta:
        model = Offer
        fields = ["offer_type", "provider", "target_audience", "amount"]

    def filter_target_audience(self, queryset, name, value):
        # target_audiences est une liste JSON : on cherche un element exact.
        return queryset.filter(target_audiences__contains=[value.strip()])

    def filter_amount(self, queryset, name, value):
        # Inconnu ne veut pas dire non eligible : une borne NULL ne filtre pas.
        return queryset.filter(
            Q(amount_min__isnull=True) | Q(amount_min__lte=value),
            Q(amount_max__isnull=True) | Q(amount_max__gte=value),
        )
