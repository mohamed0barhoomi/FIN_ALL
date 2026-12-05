"""Template provider: every reply with no model at all. This is the safety net of the demo.

Framing sentences exist in four styles: fr, en, ar (Arabic script, read by Derja and MSA readers alike)
and arabizi. Notion summaries exist in three: resume_fr, resume_derja_ar, resume_arabizi.

Products come from the FinAll platform (recommend_products), in French. The template never re-orders them; it shows
the first ones in the platform's order and renders their reasons / points to check in the visitor's style from the
structured fields (score_breakdown codes, local_agencies, known to_verify sentences). A sentence it does not know
is shown in French, as the platform wrote it: never invented, never dropped.
  fr -> resume_fr | en -> resume_fr + a one-line note | ar -> resume_derja_ar | arabizi -> resume_arabizi
No resume_en on purpose: 30 more hand-written fields tonight was not affordable (known limit, STATE.md).

Every fictitious fiche shown is marked in the text AND listed in fictif_ids, whatever SHOW_FICTITIOUS says.
Commitment wording (garanti, accepté, مضمون) never appears: the assistant orients, it does not decide.

Tone (user, Part B3): never tell someone they are wrong to use cash, and name what cash is good for before its
limits; every benefit states its cost in the same answer; no pressure ("you should", "don't miss", urgency); short
sentences, no jargon; every answer ends with one concrete next step (papers, where to go, what it costs); never
promise an approval, a rate or eligibility.
"""

from __future__ import annotations

import re
from typing import Literal, Optional

from pydantic import BaseModel, Field

from assistant.finall import vocab
from assistant.knowledge.store import Categorie, FactsPack, Notion, Texte

Style = Literal["fr", "en", "ar", "arabizi"]
NAME = "template"


class Reply(BaseModel):
    reply_text: str
    offer_ids: list[str] = Field(default_factory=list)
    notion_ids: list[str] = Field(default_factory=list)
    choices: list[str] = Field(default_factory=list)
    fictif_ids: list[str] = Field(default_factory=list)


# ------------------------------------------------------------------ strings

TYPE_LABELS: dict[Style, dict[str, str]] = {
    "fr": {"credit": "Crédit", "epargne": "Épargne", "assurance": "Assurance", "paiement": "Paiement / wallet"},
    "en": {"credit": "Credit", "epargne": "Savings", "assurance": "Insurance", "paiement": "Payment / wallet"},
    "ar": {"credit": "قرض", "epargne": "توفير", "assurance": "تأمين", "paiement": "محفظة إلكترونية"},
    "arabizi": {"credit": "kridi", "epargne": "tawfir", "assurance": "ta2min", "paiement": "wallet"},
}
# The platform's 8 insurance categories. Every label must parse back to its code (finall.vocab.category): a button
# is sent back as the next message.
CATEGORY_LABELS: dict[Style, dict[str, str]] = {
    "fr": {"health": "Santé", "vehicle": "Véhicule", "property": "Habitation", "life": "Vie et prévoyance",
           "accident": "Accident", "agricultural": "Agricole", "credit-life": "Assurance d'un prêt",
           "other": "Autre assurance"},
    "en": {"health": "Health", "vehicle": "Vehicle", "property": "Home", "life": "Life", "accident": "Accident",
           "agricultural": "Farming", "credit-life": "Loan insurance", "other": "Other insurance"},
    "ar": {"health": "صحة", "vehicle": "كرهبة", "property": "دار", "life": "حياة", "accident": "حادث",
           "agricultural": "فلاحي", "credit-life": "تأمين الكريدي", "other": "تأمين آخر"},
    "arabizi": {"health": "sa77a", "vehicle": "karhba", "property": "dar", "life": "7ayet", "accident": "ksida",
                "agricultural": "fla7a", "credit-life": "ta2min kridi", "other": "ta2min ekher"},
}
ACTIVITY_BUTTONS: dict[Style, list[str]] = {
    "fr": ["Agriculteur", "Artisan", "Commerçant", "Salarié"], "en": ["Farmer", "Artisan", "Shopkeeper", "Employee"],
    "ar": ["فلاح", "حرفي", "تاجر", "موظف"], "arabizi": ["Fella7", "7rayfi", "Tajer", "Mouwadhaf"],
}
INCOME_BUTTONS: dict[Style, list[str]] = {
    "fr": ["Chaque semaine", "Chaque mois", "Par saison", "Ça varie"],
    "en": ["Every week", "Every month", "By season", "It varies"],
    "ar": ["كل جمعة", "كل شهر", "بالموسم", "موش قارة"],
    "arabizi": ["Kol jem3a", "Kol chhar", "Bel mousem", "Mouch 9ara"],
}
STATUS_LABELS: dict[Style, dict[str, str]] = {
    "fr": {"to verify": "à vérifier", "incomplete": "incomplet"},
    "en": {"to verify": "to verify", "incomplete": "incomplete"},
    "ar": {"to verify": "يلزم التثبت", "incomplete": "ناقصة"},
    "arabizi": {"to verify": "lel tathabbot", "incomplete": "na9sa"},
}

T: dict[str, dict[Style, str]] = {
    "fictif": {"fr": "[exemple fictif]", "en": "[fictitious example]", "ar": "[مثال وهمي]", "arabizi": "[mithel wahmi]"},
    "source": {"fr": "Source : {titre} ({date})", "en": "Source: {titre} ({date})",
               "ar": "المصدر: {titre} ({date})", "arabizi": "El masdar: {titre} ({date})"},
    "en_note": {"en": "(Some details below are in French, as the platform or the fiche publishes them.)"},
    "disclaimer": {
        "fr": "Je vous oriente seulement : la décision d'éligibilité appartient à l'institution.",
        "en": "I only point you in a direction: eligibility is decided by the institution.",
        "ar": "أنا نوجّهك برك، والقرار النهائي متاع الأهلية يرجع للمؤسسة.",
        "arabizi": "Ana nwajjhek bark, el 9rar el nihe2i mta3 el ahliya yerja3 lel mo2assasa.",
    },
    # ---- the platform's recommendation (FinAll stage 2)
    "reco_intro": {"fr": "Sur la plateforme FinAll, {eligible} assurances correspondent à votre profil et {excluded} non. Voici les premières, dans l'ordre de la plateforme :",
                   "en": "On the FinAll platform, {eligible} insurances fit your profile and {excluded} do not. Here are the first ones, in the platform's order:",
                   "ar": "في منصة FinAll، فما {eligible} تأمين يتماشاو مع وضعيتك و{excluded} لا. هاذم الأوّلين، بترتيب المنصة:",
                   "arabizi": "Fel plateforme FinAll, famma {eligible} ta2min yetmachew m3a wadh3itek w {excluded} le. Hedhom el louwlin, b tartib el plateforme:"},
    "micro_intro": {"fr": "Sur la plateforme FinAll, {eligible} micro-assurances correspondent à votre profil. Voici les premières, dans l'ordre de la plateforme :",
                    "en": "On the FinAll platform, {eligible} micro-insurances fit your profile. Here are the first ones, in the platform's order:",
                    "ar": "في منصة FinAll، فما {eligible} تأمين صغير (micro-assurance) يتماشى مع وضعيتك. هاذم الأوّلين، بترتيب المنصة:",
                    "arabizi": "Fel plateforme FinAll, famma {eligible} micro-assurance yetmachew m3a wadh3itek. Hedhom el louwlin, b tartib el plateforme:"},
    # Two-pass (user, stage 2): pass 1 had no micro-insurance for this need, pass 2 shows the regular insurers.
    "micro_none": {"fr": "Il n'y a pas de micro-assurance sur la plateforme pour ce besoin. Voici ce que proposent les assureurs classiques, et ce qu'il faut demander à l'agence.",
                   "en": "There is no micro-insurance on the platform for this need. Here is what regular insurers offer, and what to ask at the agency.",
                   "ar": "ما فمّا حتى تأمين صغير (micro-assurance) في المنصة للحاجة هاذي. هاذا شنوّة تعرض شركات التأمين العادية، وشنوّة تسأل في الوكالة.",
                   "arabizi": "Ma famma 7atta micro-assurance fel plateforme l el 7aja hedhi. Hedha chnowa ya3rdhou les assurances el 3adiyin, w chnowa tes2el fel agence."},
    # The platform's own "not a micro-insurance" excluded reason and count (user: scarcity numbers, no editorial).
    "micro_scarcity": {"fr": "Sur {total} produits de la plateforme, {count} sont écartés : « {reason} ».",
                       "en": "Of the platform's {total} products, {count} are set aside: not a micro-insurance.",
                       "ar": "من {total} منتوج في المنصة، {count} تنحّاو: موش تأمين صغير (micro-assurance).",
                       "arabizi": "Men {total} produit fel plateforme, {count} tna77aw: mouch micro-assurance."},
    # Credit-life (user rule): its precondition comes first; without a mentioned loan it is never recommended.
    "credit_life_pre": {"fr": "Assurance liée à un prêt : elle rembourse votre prêt s'il vous arrive quelque chose. Elle n'est utile que si vous avez un prêt ou en prenez un.",
                        "en": "Loan insurance: it repays your loan if something happens to you. It is only useful if you have a loan or are taking one.",
                        "ar": "تأمين مربوط بقرض: يخلّص عليك القرض كان صارلك حاجة. ما ينفع كان إذا عندك قرض ولا باش تاخو واحد.",
                        "arabizi": "Ta2min marbout b kridi: ykhalles 3lik el kridi ken saralek 7aja. Ma yenfa3 ken ken 3andek kridi wala bech takhou wa7ed."},
    "credit_life_skipped": {"fr": "J'ai laissé de côté {n} assurance(s) liée(s) à un prêt : elles ne servent que si vous avez un prêt.",
                            "en": "I left out {n} loan insurance(s): they are only useful if you have a loan.",
                            "ar": "نحّيت {n} تأمين مربوط بقرض: ما ينفعو كان إذا عندك قرض.",
                            "arabizi": "Na77it {n} ta2min marbout b kridi: ma yenf3ou ken ken 3andek kridi."},
    "reco_why": {"fr": "Pourquoi : {x}", "en": "Why: {x}", "ar": "علاش: {x}", "arabizi": "3lech: {x}"},
    "reco_check": {"fr": "À vérifier : {x}", "en": "To check: {x}", "ar": "تثبّت من: {x}", "arabizi": "Tsabbet: {x}"},
    "reco_status": {"fr": "Informations à confirmer à l'agence (statut sur la plateforme : {status}).",
                    "en": "Information to confirm at the agency (status on the platform: {status}).",
                    "ar": "المعلومات هاذي يلزم تتثبّت منها في الوكالة (الحالة في المنصة: {status}).",
                    "arabizi": "Tsabbet fel ma3loumet hedhi fel agence (el 7ala fel plateforme: {status})."},
    "reco_source": {"fr": "Source : {url}", "en": "Source: {url}", "ar": "المصدر: {url}", "arabizi": "El masdar: {url}"},
    "reco_none": {"fr": "Aucune assurance de la plateforme ne correspond à tout ce que vous avez indiqué ({excluded} écartées). Les raisons principales :",
                  "en": "No insurance on the platform fits everything you told me ({excluded} left out). The main reasons:",
                  "ar": "حتى تأمين في المنصة ما يتماشى مع كل اللي قلتهولي ({excluded} تنحّاو). الأسباب الرئيسية:",
                  "arabizi": "7atta ta2min fel plateforme ma yetmacha m3a kol elli 9oltehouli ({excluded} tna77aw). El asbab erra2isiya:"},
    "reco_none_change": {"fr": "Vous pouvez choisir une autre catégorie :", "en": "You can pick another category:",
                         "ar": "تنجم تختار نوع آخر:", "arabizi": "Tnajjem tekhtar naw3 ekher:"},
    "reco_step": {"fr": "Prochaine étape : passez dans une agence {company} ({n} dans votre gouvernorat selon la plateforme) et demandez un devis.",
                  "en": "Next step: go to a {company} agency ({n} in your governorate according to the platform) and ask for a quote.",
                  "ar": "الخطوة الجاية: امشي لوكالة {company} ({n} في ولايتك حسب المنصة) واطلب تسعيرة.",
                  "arabizi": "El khatwa ejjeya: emchi l agence {company} ({n} fi wileytek 7asb el plateforme) w otlob devis."},
    "reco_step_noagency": {"fr": "Prochaine étape : contactez {company} et demandez un devis.",
                           "en": "Next step: contact {company} and ask for a quote.",
                           "ar": "الخطوة الجاية: اتصل بـ {company} واطلب تسعيرة.",
                           "arabizi": "El khatwa ejjeya: ettasel b {company} w otlob devis."},
    "snapshot": {"fr": "(Données produits : copie locale de la plateforme du {date}.)",
                 "en": "(Product data: local copy of the platform from {date}.)",
                 "ar": "(معطيات المنتوجات: نسخة محلية من المنصة بتاريخ {date}.)",
                 "arabizi": "(Ma3loumet el produits: nos5a ma7alliya mel plateforme mta3 {date}.)"},
    "plateforme_indisponible": {"fr": "Je n'arrive pas à joindre la plateforme FinAll pour l'instant, et je n'ai pas de copie locale pour cette recherche. Je peux toujours vous expliquer une notion.",
                                "en": "I cannot reach the FinAll platform right now, and I have no local copy for this search. I can still explain a notion.",
                                "ar": "ما نجمتش نوصل لمنصة FinAll توا، وما عنديش نسخة محلية للبحث هذا. أما نجم نفسّرلك مفهوم.",
                                "arabizi": "Ma najjemtech nousel lel plateforme FinAll tawa, w ma 3andich nos5a ma7alliya lel ba7th hedha. Ama najjem nfasserlek mafhoum."},
    "hors_plateforme": {"fr": "La plateforme FinAll ne liste pas de produits pour {famille} : elle compare les assurances. Je peux vous expliquer ce que c'est, ou chercher une assurance avec vous.",
                        "en": "The FinAll platform does not list products for {famille}: it compares insurances. I can explain what it is, or look for an insurance with you.",
                        "ar": "منصة FinAll ما فيهاش منتوجات متاع {famille}: تقارن في التأمينات. نجم نفسّرلك شنوّة، ولا نلوّجو مع بعضنا على تأمين.",
                        "arabizi": "El plateforme FinAll ma fihech produits mta3 {famille}: t9aren fel ta2minat. Najjem nfasserlek chnowa, wala nlawjou m3a ba3dhna 3la ta2min."},
    "objet_absent": {"fr": "Aucune catégorie d'assurance de la plateforme ne correspond à « {objet} ». Voici celles qui existent :",
                     "en": "No insurance category on the platform matches \"{objet}\". Here are the ones that exist:",
                     "ar": "حتى نوع تأمين في المنصة ما يتماشى مع «{objet}». هاذم الأنواع الموجودة:",
                     "arabizi": "7atta naw3 ta2min fel plateforme ma yetmacha m3a \"{objet}\". Hedhom el anwa3 el mawjouda:"},
    # A limited budget (never a price: no insurer publishes one). Said once, before the discovery question.
    "budget_ack": {"fr": "Compris, votre budget est limité. La plateforme a des micro-assurances, pensées pour les revenus modestes ou irréguliers. Le tarif n'est pas publié : l'agence vous fait un devis.",
                   "en": "Understood, your budget is limited. The platform has micro-insurances, designed for modest or irregular incomes. No price is published: the agency gives you a quote.",
                   "ar": "فهمتك، البودجي متاعك محدود. المنصة فيها ميكرو تأمينات معمولة للدخل الصغير ولا اللي موش ثابت. السوم موش منشور: الوكالة تعطيك ديفي.",
                   "arabizi": "Fhemtek, el budget mte3ek m7doud. El plateforme fiha micro-assurances ma3moulin lel dakhl el sghir wala elli mouch thabet. El soum mouch manchour: el agence ta3tik devis."},
    "q_categorie": {"fr": "Que voulez-vous protéger ?",
                         "en": "What do you want to protect?",
                         "ar": "شنوة تحب تحمي؟",
                         "arabizi": "Chnowa t7eb t7mi?"},
    "q_governorate": {"fr": "Dans quel gouvernorat habitez-vous ? Je regarde les agences près de chez vous.",
                      "en": "Which governorate do you live in? I will look at the agencies near you.",
                      "ar": "في أنا ولاية تسكن؟ باش نشوف الوكالات القريبة منك.",
                      "arabizi": "Fi ana wileya tseken? Bech nchouf el agences elli 9rib lik."},
    "q_activity": {"fr": "Quel est votre travail ?", "en": "What is your work?", "ar": "شنوة خدمتك؟",
                   "arabizi": "Chnowa khedmtek?"},
    "q_income_frequency": {"fr": "Votre argent rentre comment : chaque semaine, chaque mois, par saison, ou ça varie ?",
                           "en": "How does your money come in: every week, every month, by season, or does it vary?",
                           "ar": "فلوسك كيفاش تدخل: كل جمعة، كل شهر، بالموسم، ولا موش قارة؟",
                           "arabizi": "Flousek kifech todkhol: kol jem3a, kol chhar, bel mousem, wala mouch 9ara?"},
    "notion_follow": {"fr": "Voulez-vous que je cherche une offre de ce type adaptée à votre situation ?",
                      "en": "Would you like me to look for an offer of this kind that fits your situation?",
                      "ar": "تحب نلوّجلك على عرض من النوع هذا يناسب وضعيتك؟",
                      "arabizi": "T7eb nlawejlek 3la 3ardh men naw3 hedha ynasseb wadh3itek?"},
    "greet": {"fr": "Bonjour ! Je peux vous expliquer une notion (crédit, épargne, assurance, wallet) ou vous orienter vers une offre. Que cherchez-vous ?",
              "en": "Hello! I can explain a notion (credit, savings, insurance, wallet) or point you to an offer. What are you looking for?",
              "ar": "أهلا! نجم نفسّرلك مفهوم (قرض، توفير، تأمين، محفظة) ولا نوجّهك لعرض. شنوة تلوّج؟",
              "arabizi": "Ahla! Najjem nfasserlek mafhoum (kridi, tawfir, ta2min, wallet) wala nwajjhek l 3ardh. Chnowa tlawej?"},
    "thanks": {"fr": "Avec plaisir. Puis-je vous aider pour autre chose ?", "en": "You're welcome. Can I help with anything else?",
               "ar": "بكل فرحة. نجم نعاونك في حاجة أخرى؟", "arabizi": "B kol far7a. Najjem n3awnek f 7aja okhra?"},
    "bye": {"fr": "Au revoir, et bonne journée !", "en": "Goodbye, have a good day!",
            "ar": "بالسلامة، نهارك زين!", "arabizi": "Bislama, nharek zin!"},
    "ack": {"fr": "D'accord. Que cherchez-vous : crédit, épargne, assurance ou paiement ?",
            "en": "All right. What are you looking for: credit, savings, insurance or payment?",
            "ar": "باهي. شنوة تلوّج: قرض، توفير، تأمين ولا خلاص؟",
            "arabizi": "Behi. Chnowa tlawej: kridi, tawfir, ta2min wala khlas?"},
    "wellbeing": {"fr": "Très bien, merci ! Comment puis-je vous aider : crédit, épargne, assurance ou paiement ?",
                  "en": "Very well, thank you! How can I help: credit, savings, insurance or payment?",
                  "ar": "لاباس، يعيشك! كيفاش نجم نعاونك: قرض، توفير، تأمين ولا خلاص؟",
                  "arabizi": "Labes, y3aychek! Kifech najjem n3awnek: kridi, tawfir, ta2min wala khlas?"},
    "meta": {"fr": "Je suis un assistant qui explique les services financiers et oriente vers des offres du catalogue. Je ne souscris rien et je ne décide pas de l'éligibilité.",
             "en": "I am an assistant that explains financial services and points to offers in the catalogue. I do not subscribe you to anything and I do not decide eligibility.",
             "ar": "أنا مساعد نفسّر الخدمات المالية ونوجّه للعروض اللي في الكتالوغ. ما نسجّلك في حتى شي وما نقررش الأهلية.",
             "arabizi": "Ana mosa3ed nfasser el khadamet el maliya w nwajjeh lel 3rodh elli fel catalogue. Ma nsajjlek f 7atta chay w ma n9arrerch el ahliya."},
    "refus": {"fr": "Cette question sort de mon domaine. Je peux expliquer le crédit, l'épargne, l'assurance ou le paiement mobile, et vous orienter vers une offre.",
              "en": "That question is outside my scope. I can explain credit, savings, insurance or mobile payment, and point you to an offer.",
              "ar": "السؤال هذا خارج اختصاصي. نجم نفسّر القرض، التوفير، التأمين ولا الخلاص بالتليفون، ونوجّهك لعرض.",
              "arabizi": "Sou2al hedha kharej ekhtisasi. Najjem nfasser el kridi, et-tawfir, et-ta2min wala el khlas bel telifoun, w nwajjhek l 3ardh."},
    # The last resort when even the routing model says "unclear" without a usable question (MODEL_FALLBACK on):
    # what we CAN do, with two concrete examples, never a bare apology. Buttons attached by the caller.
    # Relevance floor (user): a family word alone does not answer a notion question. Say which subject is missing,
    # name the family we do cover, offer the choices.
    "notion_absente": {"fr": "Je n'ai pas encore de fiche qui explique « {sujet} ». Sur {famille}, je peux vous expliquer : {liste}. Ou nous cherchons ensemble une offre.",
                       "en": "I do not have a fiche yet that explains \"{sujet}\". About {famille}, I can explain: {liste}. Or we can look for an offer together.",
                       "ar": "ما عنديش للتوّة فيشة تفسّر «{sujet}». على {famille}، نجم نفسّرلك: {liste}. ولا نلوّجو مع بعضنا على عرض.",
                       "arabizi": "Ma 3andich fiche tfasser «{sujet}» tawa. 3la {famille}, najjem nfasserlek: {liste}. Wala nlawjou m3a ba3dhna 3la 3ardh."},
    "notion_absente_vide": {"fr": "Je n'ai pas encore de fiche qui explique « {sujet} », ni d'autre fiche d'explication sur {famille}. Nous pouvons en revanche chercher une offre ensemble.",
                            "en": "I do not have a fiche yet that explains \"{sujet}\", nor any other explanation about {famille}. We can look for an offer together, though.",
                            "ar": "ما عنديش للتوّة فيشة تفسّر «{sujet}»، ولا فيشة أخرى تفسّر {famille}. أما نجمو نلوّجو مع بعضنا على عرض.",
                            "arabizi": "Ma 3andich fiche tfasser «{sujet}» tawa, w la fiche okhra tfasser {famille}. Ama najmou nlawjou m3a ba3dhna 3la 3ardh."},
    # Never the same answer twice in a row (user): say it, ask what is unclear, offer what is adjacent.
    "deja_dit": {"fr": "Je viens de vous répondre là-dessus. Dites-moi ce qui n'est pas clair, ou choisissez un sujet proche.",
                 "en": "I just answered that. Tell me what is not clear, or pick a related topic.",
                 "ar": "توّا جاوبتك على هاذي. قلّي شنوّة اللي موش واضح، ولا اختار موضوع قريب.",
                 "arabizi": "Taw jawebtek 3la hedhi. 9olli chnowa elli mouch wadh7, wala ikhtar mawdhou3 9rib."},
    # The routing model picked a family but not a fiche: the TEMPLATE asks, from that family (the model writes nothing).
    "clarifier_famille": {"fr": "Si je comprends bien, vous parlez de {famille}. Je vous l'explique, ou nous cherchons une offre ?",
                          "en": "If I understand well, you are asking about {famille}. Shall I explain it, or look for an offer?",
                          "ar": "كان فهمتك مليح، تحكي على {famille}. نفسّرهولك، ولا نلوّجو على عرض؟",
                          "arabizi": "Ken fhemtek mli7, t7ki 3la {famille}. Nfasserhoulek, wala nlawjou 3la 3ardh?"},
    "dernier_recours": {"fr": "Je peux par exemple vous expliquer ce qu'est un crédit, ou vous trouver une assurance que vous payez en espèces. Choisissez ci-dessous, ou dites-le avec vos mots.",
                        "en": "For example, I can explain what a loan is, or find you an insurance you can pay in cash. Pick below, or say it in your own words.",
                        "ar": "مثلا نجم نفسّرلك شنوّة الكريدي، ولا نلوّجلك على تأمين تخلّصو بالكاش. اختار من تحت، ولا قولها بكلامك.",
                        "arabizi": "Mathalan najjem nfasserlek chnowa el kridi, wala nlawejlek 3la ta2min tkhalles bel cash. Ikhtar men louta, wala 9oulha b klemek."},
    "inconnu": {"fr": "Je n'ai pas bien compris. Je peux vous expliquer une notion ou vous orienter vers une offre : que cherchez-vous ?",
                "en": "I did not quite understand. I can explain a notion or point you to an offer: what are you looking for?",
                "ar": "ما فهمتكش مليح. نجم نفسّرلك مفهوم ولا نوجّهك لعرض: شنوة تلوّج؟",
                "arabizi": "Ma fhemtekch mli7. Najjem nfasserlek mafhoum wala nwajjhek l 3ardh: chnowa tlawej?"},
    "context_intro": {"fr": "Voici le détail de ce produit, tel que la plateforme le publie :",
                      "en": "Here are the details of this product, as the platform publishes them:",
                      "ar": "هاذي تفاصيل المنتوج هذا، كيما تنشرها المنصة:",
                      "arabizi": "Hedhi tafasil el produit hedha, kima tanchorha el plateforme:"},
    "coverages": {"fr": "Ce qui est couvert : {x}", "en": "Coverage: {x}", "ar": "التغطيات: {x}", "arabizi": "Etaghtiyet: {x}"},
    "not_published": {"fr": "non publié", "en": "not published", "ar": "موش منشور", "arabizi": "mouch manchour"},
    "exclusions": {"fr": "Exclusions : {x}", "en": "Exclusions: {x}", "ar": "الاستثناءات: {x}", "arabizi": "El esti4na2at: {x}"},
    # Only English: the visitor's language is one we cannot write (pipeline.foreign_language).
    "langue_non_supportee": {"en": "Sorry, I can only answer in Tunisian Derja (Arabic script or Arabizi), Arabic, French or English. Please write your question in one of these languages."},
    # ---- Part B: avantage answers, honest no-match, re-asking differently, next steps, cash
    "cash_respect": {"fr": "Le liquide a de vrais avantages : on le voit, on le contrôle, et on peut payer partout avec.",
                     "en": "Cash has real strengths: you can see it, you control it, and you can pay with it anywhere.",
                     "ar": "الكاش عندو مزاياه: تشوفو بعينك، تتحكّم فيه، وتخلّص بيه في كل بلاصة.",
                     "arabizi": "El cash 3andou mzeyeh: tchoufou b 3inek, tet7akkem fih, w tkhalles bih f kol blasa."},
    "gain": {"fr": "Ce que vous y gagnez : {x}", "en": "What you gain: {x}", "ar": "شنوة تربح: {x}",
             "arabizi": "Chnowa terba7: {x}"},
    "cout": {"fr": "Ce que ça coûte : {x}", "en": "What it costs: {x}", "ar": "شنوة يكلّفك: {x}",
             "arabizi": "Chnowa ykallfek: {x}"},
    "avantage_sans_fiche": {"fr": "Je n'ai pas encore de fiche qui explique ce que cela vous apporterait. Je peux vous expliquer le crédit, l'épargne, l'assurance ou le wallet.",
                            "en": "I do not have a fiche yet that explains what this would bring you. I can explain credit, savings, insurance or the wallet.",
                            "ar": "ما عنديش فيشة توا تفسّر شنوة تستفيد من هذا. نجم نفسّرلك القرض، التوفير، التأمين ولا المحفظة.",
                            "arabizi": "Ma 3andich fiche tawa tfasser chnowa testafed men hedha. Najjem nfasserlek el kridi, et-tawfir, et-ta2min wala el wallet."},
    "step_ask": {"fr": "Prochaine étape : demandez-moi quels papiers apporter et où aller.",
                 "en": "Next step: ask me which papers to bring and where to go.",
                 "ar": "الخطوة الجاية: اسألني على الأوراق اللي يلزمك ووين تمشي.",
                 "arabizi": "El khatwa ejjeya: es2elni 3al war9at elli yelzmouk w win temchi."},
    "reask": {"fr": "Il me manque une seule chose pour chercher : {missing}. Choisissez ci-dessous ou écrivez-le.",
              "en": "I need just one more thing to search: {missing}. Pick below or type it.",
              "ar": "ناقصتني حاجة وحدة باش نلوّج: {missing}. اختار من تحت ولا اكتبها.",
              "arabizi": "Na9setni 7aja we7da bech nlawej: {missing}. Ekhtar men ta7t wala ektebha."},
    "apology": {"fr": "Désolé, un problème technique m'a empêché de répondre. Pouvez-vous reformuler votre question ?",
                "en": "Sorry, a technical problem stopped me from answering. Could you rephrase your question?",
                "ar": "سامحني، صارت مشكلة تقنية ومنعتني نجاوب. تنجم تعاود تكتب سؤالك؟",
                "arabizi": "Sam7ni, sarret mochkla te9niya w mna3etni nejweb. Tnajjem t3awed tekteb sou2alek?"},
}
_SUMMARY_FIELD: dict[Style, str] = {"fr": "resume_fr", "en": "resume_fr", "ar": "resume_derja_ar", "arabizi": "resume_arabizi"}


def t(key: str, style: Style, **kw) -> str:
    table = T[key]
    return table.get(style, table.get("fr", "")).format(**kw)


def type_choices(style: Style) -> list[str]:
    return list(TYPE_LABELS[style].values())


# ------------------------------------------------------------------ notion blocks

def _source_line(f: Notion, style: Style) -> str:
    line = t("source", style, titre=f.source.titre, date=f.source.date)
    if f.source.url:
        line += f" — {f.source.url}"
    if f.fictif:
        line += " " + t("fictif", style)
    return line


def _summary(f: Notion, style: Style) -> str:
    return getattr(f, _SUMMARY_FIELD[style])


def _texte(x: Texte, style: Style) -> str:
    return {"fr": x.fr, "en": x.fr, "ar": x.derja_ar, "arabizi": x.arabizi}[style]


def _notion_block(n: Notion, style: Style) -> str:
    head = f"{n.titre}\n" if style in ("fr", "en") else ""
    step = f"\n{_texte(n.etape, style)}" if n.etape else ""
    return f"{head}{_summary(n, style)}{step}\n{_source_line(n, style)}"


def _fictif_ids(fiches) -> list[str]:
    return [f.id for f in fiches if f.fictif]


# ------------------------------------------------------------------ the platform's products, in the visitor's style

# score_breakdown criterion -> the reason in our styles (fr: the platform's own sentence, always verbatim).
_CRITERION_TEXT: dict[str, dict[Style, str]] = {
    "category": {"en": "The type of insurance you asked for: {categorie}", "ar": "نوع التأمين اللي طلبتو: {categorie}",
                 "arabizi": "Naw3 etta2min elli tlabtou: {categorie}"},
    "open_to_individuals": {"en": "Open to individuals: personal cover", "ar": "مفتوح للأفراد: تغطية شخصية",
                            "arabizi": "Mafthou7 lel afrad: taghtia chakhsiya"},
    "local_agency": {"en": "{n} {company} agencies in your governorate ({gov})",
                     "ar": "فما {n} وكالة {company} في ولايتك ({gov})",
                     "arabizi": "Famma {n} agence {company} fi wileytek ({gov})"},
    "coverages_published": {"en": "Detailed coverage published by the company", "ar": "الشركة نشرت التغطيات بالتفصيل",
                            "arabizi": "Echarika nachret etaghtiyet bel tafsil"},
}
# Known to_verify sentences (matched on their folded start) -> the same advice in our styles. The quote message is
# THEIRS ("Tarif non publié : demandez un devis à l'agence"): rephrased, never written by us.
_VERIFY_TEXT: list[tuple[str, dict[Style, str]]] = [
    ("exclusions non publiees", {"en": "Exclusions not published: ask for the general conditions.",
                                 "ar": "الحالات اللي ما يغطيهاش موش منشورة: اطلب الشروط العامة.",
                                 "arabizi": "El 7alet elli ma yghattihech mouch manchoura: otlob echourout el 3amma."}),
    ("procedure de sinistre non publiee", {"en": "Claim procedure not published: ask at the agency.",
                                           "ar": "طريقة التصريح بالحادث موش منشورة: اسأل في الوكالة.",
                                           "arabizi": "Kifech tsarre7 b 7adeth mouch manchoura: es2el fel agence."}),
    ("tarif non publie", {"en": "Price not published: ask the agency for a quote.",
                          "ar": "السوم موش منشور: اطلب تسعيرة من الوكالة.",
                          "arabizi": "Essoum mouch manchour: otlob devis (tas3ira) mel agence."}),
    ("revenus irreguliers", {"en": "Irregular income: ask whether the premium can be paid in several instalments.",
                             "ar": "دخلك موش قار: اسأل كان الاشتراك ينجم يتخلّص على مرات.",
                             "arabizi": "Dakhlek mouch 9ar: es2el ken el ichtirak yetkhallas 3la marrat."}),
]
_EXCLUDED_RE = re.compile(r"^Catégorie (?P<x>.+), vous cherchez : (?P<y>.+)$")
_EXCLUDED_TEXT: dict[Style, str] = {"en": "Category {x}, you are looking for {y}", "ar": "نوع {x}، وانت تلوّج على {y}",
                                    "arabizi": "Naw3 {x}, w enti tlawej 3la {y}"}


def _cat_label(code: Optional[str], style: Style, fallback: str = "") -> str:
    return CATEGORY_LABELS[style].get(code or "", fallback or (code or ""))


def product_reasons(rec: dict, style: Style, client: Optional[dict] = None) -> tuple[list[str], bool]:
    """(reasons in the visitor's style, in the platform's order; True if some stayed in French)."""
    reasons = [str(r) for r in rec.get("reasons") or []]
    if style == "fr":
        return reasons, False
    crit = [b.get("criterion") for b in rec.get("score_breakdown") or [] if isinstance(b, dict)]
    if len(crit) != len(reasons):
        return reasons, bool(reasons)
    out, french = [], False
    gov = (client or {}).get("governorate") or ""
    for c, r in zip(crit, reasons):
        tpl = _CRITERION_TEXT.get(c or "", {}).get(style)
        if tpl is None or (c == "local_agency" and rec.get("local_agencies") is None):
            out.append(r)
            french = True
            continue
        out.append(tpl.format(categorie=_cat_label(rec.get("category"), style, rec.get("category_label") or ""),
                              n=rec.get("local_agencies"), company=rec.get("company_name") or "", gov=gov))
    return out, french


def product_to_verify(rec: dict, style: Style) -> tuple[list[str], bool]:
    items = [str(v) for v in rec.get("to_verify") or []]
    if style == "fr":
        return items, False
    out, french = [], False
    for v in items:
        f = vocab.fold(v)
        hit = next((txt[style] for start, txt in _VERIFY_TEXT if f.startswith(start)), None)
        out.append(hit or v)
        french = french or hit is None
    return out, french


def status_line(rec: dict, style: Style) -> str:
    """Empty when verified. Otherwise: the information must be confirmed at the agency."""
    status = rec.get("status")
    if status == "verified":
        return ""
    return t("reco_status", style, status=STATUS_LABELS[style].get(status or "", status or "?"))


def product_head(rec: dict, style: Style) -> str:
    cat = _cat_label(rec.get("category"), style, rec.get("category_label") or "")
    return f"• {rec.get('name')} — {rec.get('company_name')} ({cat})"


def precondition(rec: dict, style: Style) -> str:
    """Credit-life only pays out against a loan: said before anything else about it."""
    return t("credit_life_pre", style) if rec.get("category") == "credit-life" else ""


def product_block(rec: dict, style: Style, client: Optional[dict] = None) -> tuple[str, bool]:
    reasons, f1 = product_reasons(rec, style, client)
    checks, f2 = product_to_verify(rec, style)
    lines = [product_head(rec, style)]
    if pre := precondition(rec, style):
        lines.append("  " + pre)
    if reasons:
        lines.append("  " + t("reco_why", style, x="") .rstrip())
        lines += [f"    – {r}" for r in reasons]
    if checks:
        lines.append("  " + t("reco_check", style, x="").rstrip())
        lines += [f"    – {c}" for c in checks]
    if st := status_line(rec, style):
        lines.append("  " + st)
    if rec.get("source_url"):
        lines.append("  " + t("reco_source", style, url=rec["source_url"]))
    return "\n".join(lines), f1 or f2


def _snapshot_date(cached_at: Optional[str]) -> str:
    return (cached_at or "")[:16].replace("T", " ")


def reco_footer(pack: FactsPack, style: Style) -> list[str]:
    """Code-owned end of every product answer: disclaimer, one concrete next step, the snapshot note."""
    lines = [t("disclaimer", style)]
    first = pack.products[0] if pack.products else None
    if first is not None:
        n = first.get("local_agencies")
        company = first.get("company_name") or ""
        lines.append(t("reco_step", style, company=company, n=n) if n else t("reco_step_noagency", style, company=company))
    if pack.source == "cache":
        lines.append(t("snapshot", style, date=_snapshot_date(pack.cached_at)))
    return lines


def micro_lines(micro: Optional[str], micro_excluded: Optional[dict], style: Style, *, skipped: int = 0) -> list[str]:
    """What the two passes found, in the platform's own numbers: no micro-insurance for this need (pass 2 shown),
    then its "not a micro-insurance" count out of the total, then the credit-life products set aside."""
    lines = [t("micro_none", style)] if micro == "regular" else []
    me = micro_excluded or {}
    if micro in ("micro", "regular") and me.get("count") is not None and me.get("total"):
        lines.append(t("micro_scarcity", style, total=me["total"], count=me["count"], reason=me.get("reason", "")))
    if skipped:
        lines.append(t("credit_life_skipped", style, n=skipped))
    return lines


def reco_intro(pack: FactsPack, style: Style) -> str:
    if pack.micro == "micro":
        return t("micro_intro", style, eligible=pack.reco.get("eligible_count", len(pack.products)))
    return t("reco_intro", style, eligible=pack.reco.get("eligible_count", len(pack.products)),
             excluded=pack.reco.get("excluded_count", 0))


def reco_head(pack: FactsPack, style: Style) -> list[str]:
    return micro_lines(pack.micro, pack.micro_excluded, style, skipped=pack.skipped) + [reco_intro(pack, style)]


def from_facts(pack: FactsPack, style: Style) -> Reply:
    if pack.notions:
        return notion_reply(pack.notions, style, categorie=None)
    client = pack.reco.get("client") or {}
    blocks, french = [], False
    for rec in pack.products:
        b, f = product_block(rec, style, client)
        blocks.append(b)
        french = french or f
    lines = ([t("en_note", style)] if style == "en" and french else []) + reco_head(pack, style) + blocks
    lines += reco_footer(pack, style)
    return Reply(reply_text="\n\n".join(lines), offer_ids=[r.get("product_id") for r in pack.products])


def compose(pack: FactsPack, style: Style, body: str, categorie: Optional[Categorie] = None) -> Reply:
    """A model-written body inside the code-owned frame: the ids, the counts, each product's name, status and source,
    the disclaimer and the next step never depend on what the model wrote."""
    if pack.notions:
        lines = [body.strip()] + [_source_line(n, style) for n in pack.notions]
        choices: list[str] = []
        if categorie:
            lines.append(t("notion_follow", style))
            choices = [TYPE_LABELS[style][categorie]]
        return Reply(reply_text="\n\n".join(lines), notion_ids=[n.id for n in pack.notions], choices=choices,
                     fictif_ids=_fictif_ids(pack.notions))
    pre = next((x for r in pack.products if (x := precondition(r, style))), "")
    lines = reco_head(pack, style) + ([pre] if pre else []) + [body.strip()]
    for rec in pack.products:
        part = [product_head(rec, style)]
        if st := status_line(rec, style):
            part.append("  " + st)
        if rec.get("source_url"):
            part.append("  " + t("reco_source", style, url=rec["source_url"]))
        lines.append("\n".join(part))
    lines += reco_footer(pack, style)
    return Reply(reply_text="\n\n".join(lines), offer_ids=[r.get("product_id") for r in pack.products])


def excluded_reason(reason: str, style: Style) -> str:
    if style == "fr":
        return reason
    m = _EXCLUDED_RE.match(reason.strip())
    if not m:
        return reason
    x, y = vocab.CATEGORY_FR_LABELS.get(m["x"]), vocab.CATEGORY_FR_LABELS.get(m["y"])
    if x is None or y is None:
        return reason
    return _EXCLUDED_TEXT[style].format(x=_cat_label(x, style), y=_cat_label(y, style))


def reco_none(reco: dict, style: Style, *, source: str = "live", cached_at: Optional[str] = None,
              micro: Optional[str] = None, micro_excluded: Optional[dict] = None, skipped: int = 0) -> Reply:
    """No product fits: the platform's own excluded reasons and counts ("26 fit, 312 don't, and here is why"), then
    the other categories as buttons."""
    # The scarcity line if the caller passes it (never "here is what regular insurers offer": nothing is offered).
    lines = micro_lines("micro" if micro else None, micro_excluded, style, skipped=skipped)
    lines.append(t("reco_none", style, excluded=reco.get("excluded_count", 0)))
    for item in (reco.get("excluded_reasons") or [])[:3]:
        lines.append(f"• {excluded_reason(str(item.get('reason', '')), style)} : {item.get('count')}")
    lines.append(t("reco_none_change", style))
    if source == "cache":
        lines.append(t("snapshot", style, date=_snapshot_date(cached_at)))
    asked = (reco.get("client") or {}).get("category")
    return Reply(reply_text="\n\n".join(lines),
                 choices=[v for k, v in CATEGORY_LABELS[style].items() if k != asked])


def plateforme_indisponible(style: Style) -> Reply:
    return Reply(reply_text=t("plateforme_indisponible", style),
                 choices=[EXPLAIN_BUTTON[style].format(famille=FAMILY_NAMES[style][f]) for f in ("assurance", "credit")])


def hors_plateforme(famille: str, style: Style) -> Reply:
    name = FAMILY_NAMES[style][famille]
    return Reply(reply_text=t("hors_plateforme", style, famille=name),
                 choices=[EXPLAIN_BUTTON[style].format(famille=name),
                          FIND_BUTTON[style].format(famille=FAMILY_NAMES[style]["assurance"])])


def objet_absent(objet: str, style: Style) -> Reply:
    return Reply(reply_text=t("objet_absent", style, objet=objet), choices=category_choices(style))


def describe_product(p: dict, style: Style, *, source: str = "live", cached_at: Optional[str] = None) -> Reply:
    """A product open on screen (contexte), from get_product. A null field is "not published", never filled in."""
    np = t("not_published", style)
    cov = [str(c) for c in p.get("coverages") or []]
    exc = p.get("exclusions")
    exc_txt = np if exc in (None, [], "") else (", ".join(exc) if isinstance(exc, list) else str(exc))
    lines = ([t("en_note", style)] if style == "en" else []) + [t("context_intro", style), product_head(p, style)]
    if p.get("short_description"):
        lines.append(str(p["short_description"]))
    lines.append(t("coverages", style, x="; ".join(cov) if cov else np))
    lines.append(t("exclusions", style, x=exc_txt))
    if st := status_line(p, style):
        lines.append(st)
    if p.get("source_url"):
        lines.append(t("reco_source", style, url=p["source_url"]))
    lines.append(t("disclaimer", style))
    if source == "cache":
        lines.append(t("snapshot", style, date=_snapshot_date(cached_at)))
    return Reply(reply_text="\n\n".join(lines), offer_ids=[p.get("id")])


# ------------------------------------------------------------------ notions, questions, small talk

def notion_reply(notions: list[Notion], style: Style, categorie: Optional[Categorie]) -> Reply:
    lines = [_notion_block(n, style) for n in notions]
    choices: list[str] = []
    if categorie:
        lines.append(t("notion_follow", style))
        choices = [TYPE_LABELS[style][categorie]]
    return Reply(reply_text="\n\n".join(lines), notion_ids=[n.id for n in notions],
                 choices=choices, fictif_ids=_fictif_ids(notions))


def category_choices(style: Style) -> list[str]:
    return list(CATEGORY_LABELS[style].values())


def question(key: str, style: Style) -> Reply:
    """The discovery questions, in the platform's order. Buttons parse back to the slot (finall.vocab)."""
    buttons = {"categorie": category_choices(style), "activity": ACTIVITY_BUTTONS[style],
               "income_frequency": INCOME_BUTTONS[style]}.get(key, [])
    return Reply(reply_text=t("q_" + key, style), choices=list(buttons))


# What a question is still missing, named when it has to be asked a second time (never the same words twice).
MISSING_LABELS: dict[Style, dict[str, str]] = {
    "fr": {"categorie": "ce que vous voulez protéger", "governorate": "votre gouvernorat (par exemple Sousse, Sfax, Kairouan)",
           "activity": "votre travail", "income_frequency": "comment votre argent rentre"},
    "en": {"categorie": "what you want to protect", "governorate": "your governorate (for example Sousse, Sfax, Kairouan)",
           "activity": "your work", "income_frequency": "how your money comes in"},
    "ar": {"categorie": "شنوة تحب تحمي", "governorate": "ولايتك (مثلا سوسة، صفاقس، القيروان)",
           "activity": "خدمتك", "income_frequency": "كيفاش تدخل فلوسك"},
    "arabizi": {"categorie": "chnowa t7eb t7mi", "governorate": "wileytek (mathalan Sousse, Sfax, 9ayrawen)",
                "activity": "khedmtek", "income_frequency": "kifech todkhol flousek"},
}


def reask(key: str, style: Style) -> Reply:
    """The same question in other words, naming the one thing still missing, with the choice buttons attached."""
    return Reply(reply_text=t("reask", style, missing=MISSING_LABELS[style][key]), choices=question(key, style).choices)


def avantage_reply(av: Notion, style: Style, *, cash_first: bool = False, categorie: Optional[str] = None) -> Reply:
    """Gain, then cost (always: the fiche cannot load without it), then who it is for, then one concrete next step.
    No product inside: products come only from the platform, through the need flow (a button offers it). When the
    visitor said they live in cash, what cash is good for comes first: someone who feels judged stops listening."""
    lines: list[str] = []
    if cash_first:
        lines.append(t("cash_respect", style))
    if style == "en":
        lines.append(t("en_note", style))
    lines.append(t("gain", style, x=_texte(av.gain, style)))
    lines.append(t("cout", style, x=_texte(av.cout, style)))
    if av.pour_qui:
        lines.append(_texte(av.pour_qui, style))
    lines.append(_source_line(av, style))
    lines.append(_texte(av.etape, style) if av.etape else t("step_ask", style))
    choices = [FIND_BUTTON[style].format(famille=FAMILY_NAMES[style]["assurance"])] if categorie == "assurance" else []
    return Reply(reply_text="\n\n".join(lines), notion_ids=[av.id], fictif_ids=_fictif_ids([av]), choices=choices)


# Family names inside a sentence, and two buttons that parse back: "Chnowa el kridi?" -> the notion path (explain-verb
# + family), "N7eb el kridi" -> the need path (need verb + family).
FAMILY_NAMES: dict[Style, dict[str, str]] = {
    "fr": {"credit": "un crédit", "epargne": "l'épargne", "assurance": "une assurance", "paiement": "un wallet"},
    "en": {"credit": "a loan", "epargne": "savings", "assurance": "insurance", "paiement": "a wallet"},
    "ar": {"credit": "الكريدي", "epargne": "التوفير", "assurance": "التأمين", "paiement": "المحفظة الإلكترونية"},
    "arabizi": {"credit": "el kridi", "epargne": "el tawfir", "assurance": "el ta2min", "paiement": "el wallet"},
}
EXPLAIN_BUTTON = {"fr": "C'est quoi, {famille} ?", "en": "What is {famille}?", "ar": "شنوّة {famille}؟",
                  "arabizi": "Chnowa {famille}?"}
FIND_BUTTON = {"fr": "Je cherche {famille}", "en": "I am looking for {famille}", "ar": "نحب {famille}",
               "arabizi": "N7eb {famille}"}


def notion_button(n: Notion) -> str:
    return f"{n.titre} ?"  # a question mark: it reads back as the definition question for that fiche


def notion_absente(sujet: str, categorie: str, notions: list[Notion], style: Style) -> Reply:
    famille = FAMILY_NAMES[style][categorie]
    find = FIND_BUTTON[style].format(famille=famille)
    if notions:
        liste = ", ".join(n.titre for n in notions)
        text = t("notion_absente", style, sujet=sujet or famille, famille=famille, liste=liste)
        return Reply(reply_text=text, choices=[notion_button(n) for n in notions][:3] + [find])
    return Reply(reply_text=t("notion_absente_vide", style, sujet=sujet or famille, famille=famille), choices=[find])


def deja_dit(adjacent: list[Notion], style: Style) -> Reply:
    return Reply(reply_text=t("deja_dit", style),
                 choices=[notion_button(n) for n in adjacent][:3] or type_choices(style))


def clarifier_famille(categorie: str, style: Style) -> Reply:
    famille = FAMILY_NAMES[style][categorie]
    return Reply(reply_text=t("clarifier_famille", style, famille=famille),
                 choices=[EXPLAIN_BUTTON[style].format(famille=famille), FIND_BUTTON[style].format(famille=famille)])


def simple(key: str, style: Style, with_type_choices: bool = False) -> Reply:
    return Reply(reply_text=t(key, style), choices=type_choices(style) if with_type_choices else [])


def apology(style: Style) -> Reply:
    return Reply(reply_text=t("apology", style))
