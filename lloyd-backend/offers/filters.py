import django_filters
from django.db.models import Q

from .kashy import kashy_q
from .models import Agency, Category, Intermediary, Product, Segment, Status


class ProductFilter(django_filters.FilterSet):
    category = django_filters.ChoiceFilter(choices=Category.choices, help_text="Code de catégorie (voir /api/reference-values/).")
    company = django_filters.CharFilter(field_name="company__code", help_text="Identifiant de la compagnie, ex. co-lloyd-tunisien.")
    segment = django_filters.ChoiceFilter(choices=Segment.choices, method="filter_segment", help_text="Cible : particuliers, professionnels, entreprises, agriculteurs, associations.")
    microinsurance = django_filters.BooleanFilter(field_name="is_microinsurance", help_text="true pour la micro-assurance uniquement.")
    takaful = django_filters.BooleanFilter(field_name="is_takaful", help_text="true pour l'assurance takaful uniquement.")
    kashy = django_filters.BooleanFilter(method="filter_kashy", help_text="true : assurances qui peuvent couvrir un microcrédit Kashy.")
    status = django_filters.ChoiceFilter(choices=Status.choices)

    class Meta:
        model = Product
        fields = ["category", "company", "segment", "microinsurance", "takaful", "kashy", "status"]

    def filter_kashy(self, queryset, name, value):
        return queryset.filter(kashy_q()) if value else queryset.exclude(kashy_q())

    def filter_segment(self, queryset, name, value):
        return queryset.filter(segments__contains=[value])


class AgencyFilter(django_filters.FilterSet):
    company = django_filters.CharFilter(field_name="company__code", help_text="Identifiant de la compagnie.")
    governorate = django_filters.CharFilter(field_name="governorate", lookup_expr="iexact", help_text="Gouvernorat, ex. Sousse.")
    type = django_filters.CharFilter(field_name="agency_type", help_text="Type d'agence, ex. agence, agent.")
    status = django_filters.ChoiceFilter(choices=Status.choices)
    location_precision = django_filters.ChoiceFilter(choices=Agency.Precision.choices)
    has_position = django_filters.BooleanFilter(method="filter_has_position", help_text="true : seulement les agences placées sur la carte.")

    class Meta:
        model = Agency
        fields = ["company", "governorate", "type", "status", "location_precision", "has_position"]

    def filter_has_position(self, queryset, name, value):
        cond = ~Q(location_precision=Agency.Precision.NONE)
        return queryset.filter(cond) if value else queryset.exclude(cond)


class IntermediaryFilter(django_filters.FilterSet):
    governorate = django_filters.CharFilter(field_name="governorate", lookup_expr="iexact")
    company = django_filters.CharFilter(field_name="linked_companies__code")

    class Meta:
        model = Intermediary
        fields = ["governorate", "company"]
