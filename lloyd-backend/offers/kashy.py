"""Compatibilité avec le microcrédit Kashy (application mobile de l'équipe Taqsit).

Règle choisie par l'équipe (ce n'est pas une information publiée par les compagnies) :
une assurance est « compatible Kashy » si c'est une assurance emprunteur (catégorie
credit-life) vendue directement par une compagnie d'assurance FTUSA, et non réservée
aux prêts d'un prêteur précis. Elle peut alors couvrir le capital restant dû d'un
microcrédit Kashy, dans le cadre d'un partenariat Kashy / assureur.

Exclues : les offres liées aux crédits d'une banque (Assurances BIAT couvre les prêts
de la banque BIAT) ou d'une institution de microfinance (Enda, Taysir, Microcred).
"""
from django.db.models import Q

LENDER_BOUND_COMPANIES = {"co-assurances-biat"}


def kashy_q():
    return (
        Q(category="credit-life")
        & Q(company__ftusa_order__isnull=False)
        & ~Q(company__code__in=LENDER_BOUND_COMPANIES)
    )


def is_kashy_compatible(product) -> bool:
    company = product.company
    return (
        product.category == "credit-life"
        and company.ftusa_order is not None
        and company.code not in LENDER_BOUND_COMPANIES
    )
