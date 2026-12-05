import django_filters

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

    class Meta:
        model = Offer
        fields = ["offer_type", "provider", "target_audience"]

    def filter_target_audience(self, queryset, name, value):
        # target_audiences est une liste JSON : on cherche un element exact.
        return queryset.filter(target_audiences__contains=[value.strip()])
