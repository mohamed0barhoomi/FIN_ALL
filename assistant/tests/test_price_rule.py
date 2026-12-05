"""Stage 3: no price, ever. No Tunisian insurer publishes its rates, so a model reply that states or suggests a price
is rejected (price_claim) and the template answers. The platform's own "Tarif non publié : demandez un devis" and the
amounts an insurance PAYS (in the product's data) stay allowed."""

import pytest

from assistant.guard.validate import Rejected, validate
from assistant.providers.base import ModelOutput

ENDA_HOSP = {
    "product_id": "pr-new-enda-micro-assurance-hosp", "name": "Micro-assurance hospitalisation Enda Tamweel",
    "company_name": "Enda Tamweel", "category_label": "Santé", "is_microinsurance": True,
    "reasons": ["Type d'assurance demandé : Santé", "Micro-assurance adaptée aux revenus irréguliers"],
    "to_verify": ["Tarif non publié : demandez un devis à l'agence."],
    "short_description": "Allocation journalière de 100 dinars en cas d'hospitalisation.",
}


def check(text, style="fr"):
    validate(ModelOutput(reply_text=text, offer_ids=[ENDA_HOSP["product_id"]]), style=style, products=[ENDA_HOSP],
             notions=[], need=None)


@pytest.mark.parametrize("text, style", [
    ("Cette micro-assurance n'est pas chère et protège votre famille.", "fr"),
    ("Une offre abordable d'Enda Tamweel pour l'hospitalisation.", "fr"),
    ("L'adhésion est gratuite chez Enda Tamweel.", "fr"),
    ("Elle coûte peu, demandez à l'agence Enda Tamweel.", "fr"),
    ("This is a cheap micro-insurance from Enda Tamweel.", "en"),
    ("An affordable health cover from Enda Tamweel.", "en"),
    ("Hedhi micro-assurance rkhisa mta3 Enda Tamweel.", "arabizi"),
    ("هاذي ميكرو تأمين رخيصة متاع Enda Tamweel.", "ar"),
])
def test_a_price_claim_is_rejected(text, style):
    with pytest.raises(Rejected) as e:
        check(text, style)
    assert e.value.reason == "price_claim"


@pytest.mark.parametrize("text", [
    "Enda Tamweel verse 100 dinars par jour d'hospitalisation. Tarif non publié : demandez un devis à l'agence.",
    "Le prix n'est pas publié : demandez un devis à l'agence Enda Tamweel.",
    "Micro-assurance hospitalisation Enda Tamweel : pas de prix publié, l'agence vous fait un devis.",
])
def test_the_no_price_message_and_paid_out_amounts_pass(text):
    check(text)


def test_a_claim_word_that_is_in_the_facts_passes():
    fiche = dict(ENDA_HOSP, to_verify=["Adhésion gratuite pour les clients Enda (selon l'agence)."])
    validate(ModelOutput(reply_text="Adhésion gratuite pour les clients Enda, à confirmer à l'agence.",
                         offer_ids=[fiche["product_id"]]), style="fr", products=[fiche], notions=[], need=None)
