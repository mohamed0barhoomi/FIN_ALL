"""Template provider: every reply with no model at all. This is the safety net of the demo.

Framing sentences exist in four styles: fr, en, ar (Arabic script, read by Derja and MSA readers alike)
and arabizi. Fiche summaries exist in three: resume_fr, resume_derja_ar, resume_arabizi.
  fr -> resume_fr | en -> resume_fr + a one-line note | ar -> resume_derja_ar | arabizi -> resume_arabizi
No resume_en on purpose: 30 more hand-written fields tonight was not affordable (known limit, STATE.md).

Every fictitious fiche shown is marked in the text AND listed in fictif_ids, whatever SHOW_FICTITIOUS says.
Commitment wording (garanti, accepté, مضمون) never appears: the assistant orients, it does not decide.
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field

from assistant.knowledge.store import Categorie, FactsPack, Need, Notion, Offre, filter_offres, load_offres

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
# Choice labels must parse back into the slot they stand for (discovery.SOUS_TYPES / TYPE_WORDS).
SOUS_TYPE_LABELS: dict[Style, dict[str, str]] = {
    "fr": {"sante": "Santé", "vie": "Vie", "agricole": "Agricole", "habitation": "Habitation", "accident": "Accident"},
    "en": {"sante": "Health", "vie": "Life", "agricole": "Agriculture", "habitation": "Home", "accident": "Accident"},
    "ar": {"sante": "صحة", "vie": "حياة", "agricole": "فلاحة", "habitation": "دار", "accident": "حادث"},
    "arabizi": {"sante": "sa77a", "vie": "vie", "agricole": "fla7a", "habitation": "dar", "accident": "ksida"},
}
PERIOD_LABELS: dict[Style, dict[str, str]] = {
    "fr": {"semaine": "semaine", "trimestre": "trimestre", "annee": "an"},
    "en": {"semaine": "week", "trimestre": "quarter", "annee": "year"},
    "ar": {"semaine": "أسبوع", "trimestre": "ثلاثة أشهر", "annee": "سنة"},
    "arabizi": {"semaine": "jem3a", "trimestre": "3 chhour", "annee": "3am"},
}
HINT_LABELS: dict[Style, dict[str, str]] = {
    "fr": {"montant": "le montant", "profil": "votre activité (artisan, agriculteur…)", "age": "votre âge",
           "region": "votre gouvernorat", "sous_type": "ce que vous voulez protéger ou financer",
           "situation": "un peu plus sur votre situation"},
    "en": {"montant": "the amount", "profil": "your occupation (artisan, farmer…)", "age": "your age",
           "region": "your governorate", "sous_type": "what you want to protect or finance",
           "situation": "a little more about your situation"},
    "ar": {"montant": "المبلغ", "profil": "نشاطك (حرفي، فلاح…)", "age": "عمرك", "region": "ولايتك",
           "sous_type": "شنوة تحب تحمي ولا تموّل", "situation": "شوية تفاصيل على وضعيتك"},
    "arabizi": {"montant": "el mablagh", "profil": "chnowa ta3mel (7rayfi, fella7…)", "age": "3omrek",
                "region": "wileytek", "sous_type": "chnowa t7eb t7mi wala tmawwel",
                "situation": "chwaya tafasil 3la wadh3itek"},
}

T: dict[str, dict[Style, str]] = {
    "fictif": {"fr": "[exemple fictif]", "en": "[fictitious example]", "ar": "[مثال وهمي]", "arabizi": "[mithel wahmi]"},
    "source": {"fr": "Source : {titre} ({date})", "en": "Source: {titre} ({date})",
               "ar": "المصدر: {titre} ({date})", "arabizi": "El masdar: {titre} ({date})"},
    "en_note": {"en": "(The offer details below are in French.)"},
    "disclaimer": {
        "fr": "Je vous oriente seulement : la décision d'éligibilité appartient à l'institution.",
        "en": "I only point you in a direction: eligibility is decided by the institution.",
        "ar": "أنا نوجّهك برك، والقرار النهائي متاع الأهلية يرجع للمؤسسة.",
        "arabizi": "Ana nwajjhek bark, el 9rar el nihe2i mta3 el ahliya yerja3 lel mo2assasa.",
    },
    "intro_1": {"fr": "Voici une offre qui correspond à ce que vous avez indiqué :",
                "en": "Here is an offer that matches what you told me:",
                "ar": "هذا عرض يتماشى مع اللي قلتهولي:",
                "arabizi": "Hedha 3ardh yetmacha m3a elli 9oltehouli:"},
    "intro_2": {"fr": "Voici deux offres qui correspondent à ce que vous avez indiqué :",
                "en": "Here are two offers that match what you told me:",
                "ar": "هاذم زوز عروض يتماشاو مع اللي قلتهولي:",
                "arabizi": "Hedhom zouz 3rodh yetmachew m3a elli 9oltehouli:"},
    "intro_tie": {"fr": "{n} offres correspondent autant l'une que l'autre à ce que vous avez indiqué. En voici deux, sans ordre de préférence :",
                  "en": "{n} offers match what you told me equally well. Here are two of them, in no order of preference:",
                  "ar": "فما {n} عروض يتماشاو بنفس الدرجة مع اللي قلتهولي. هاذم زوز منهم، من غير ترتيب:",
                  "arabizi": "Famma {n} 3rodh yetmachew b nafs eddaraja m3a elli 9oltehouli. Hedhom zouz menhom, men ghir tartib:"},
    "narrow": {"fr": "Pour les départager, dites-moi {hints}.", "en": "To narrow it down, tell me {hints}.",
               "ar": "باش نفرّزهم، قلّي {hints}.", "arabizi": "Bech nfarrezhom, 9olli {hints}."},
    "others": {"fr": "({n} autre(s) offre(s) correspondent moins précisément.)",
               "en": "({n} other offer(s) match less closely.)",
               "ar": "(فما {n} عروض أخرى تتماشى بدرجة أقل.)",
               "arabizi": "(Famma {n} 3rodh okhrin yetmachew b daraja a9al.)"},
    "q_type": {"fr": "Pour vous orienter : de quel type de produit avez-vous besoin ?",
               "en": "To point you in the right direction: what kind of product do you need?",
               "ar": "باش نوجّهك: شنوة نوع الخدمة اللي تحتاجها؟",
               "arabizi": "Bech nwajjhek: chnowa naw3 el khedma elli te7tajha?"},
    # One thing per question: a bare answer ("3000") must have a single meaning (discovery.consume_answer).
    "q_montant_credit": {"fr": "Quel montant souhaitez-vous emprunter ?",
                         "en": "How much would you like to borrow?",
                         "ar": "قدّاش تحب تتسلّف؟",
                         "arabizi": "9addeh t7eb tetsallef?"},
    "q_assurance_quoi": {"fr": "Que voulez-vous protéger ?",
                         "en": "What do you want to protect?",
                         "ar": "شنوة تحب تحمي؟",
                         "arabizi": "Chnowa t7eb t7mi?"},
    "q_montant_epargne": {"fr": "Combien pourriez-vous mettre de côté chaque mois ?",
                          "en": "How much could you put aside each month?",
                          "ar": "قدّاش تنجم تحط على جنب كل شهر؟",
                          "arabizi": "9addeh tnajjem t7ott 3la jnab kol chhar?"},
    "q_par_mois": {"fr": "Vous avez indiqué un montant par {periode}. Pour comparer avec les offres, combien cela fait-il par mois ?",
                   "en": "You gave an amount per {periode}. To compare with the offers, how much is that per month?",
                   "ar": "عطيتني مبلغ في {periode}. باش نقارن مع العروض، قدّاش يجي في الشهر؟",
                   "arabizi": "3titni mablagh fel {periode}. Bech n9aren m3a el 3rodh, 9addeh yji fel chhar?"},
    # The parser could not tell which amount was meant ("2 millions", "50.000 DT"): ask before recommending.
    "q_confirm_montant": {"fr": "Pour être sûr du montant : vous voulez dire {options} ?",
                          "en": "Just to be sure of the amount: do you mean {options}?",
                          "ar": "باش نتأكد من المبلغ: تقصد {options}؟",
                          "arabizi": "Bech net2akked mel mablagh: t9oss {options}?"},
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
    "inconnu": {"fr": "Je n'ai pas bien compris. Je peux vous expliquer une notion ou vous orienter vers une offre : que cherchez-vous ?",
                "en": "I did not quite understand. I can explain a notion or point you to an offer: what are you looking for?",
                "ar": "ما فهمتكش مليح. نجم نفسّرلك مفهوم ولا نوجّهك لعرض: شنوة تلوّج؟",
                "arabizi": "Ma fhemtekch mli7. Najjem nfasserlek mafhoum wala nwajjhek l 3ardh: chnowa tlawej?"},
    "sans_source": {"fr": "Je n'ai pas de fiche qui correspond à ces critères dans le catalogue. Vous pouvez changer un critère (montant, type de produit), ou je peux vous expliquer une notion.",
                    "en": "I have no fiche matching these criteria in the catalogue. You can change a criterion (amount, product type), or I can explain a notion.",
                    "ar": "ما عنديش فيشة تتماشى مع الشروط هاذي في الكتالوغ. تنجم تبدّل شرط (المبلغ، نوع الخدمة)، ولا نفسّرلك مفهوم.",
                    "arabizi": "Ma 3andich fiche tetmacha m3a echourout hedhi fel catalogue. Tnajjem tbaddel chart (el mablagh, naw3 el khedma), wala nfasserlek mafhoum."},
    "context_intro": {"fr": "Voici le détail de cette offre :", "en": "Here are the details of this offer:",
                      "ar": "هاذي تفاصيل العرض هذا:", "arabizi": "Hedhi tafasil el 3ardh hedha:"},
    # Only English: the visitor's language is one we cannot write (pipeline.foreign_language).
    "langue_non_supportee": {"en": "Sorry, I can only answer in Tunisian Derja (Arabic script or Arabizi), Arabic, French or English. Please write your question in one of these languages."},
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


# ------------------------------------------------------------------ fiche blocks

def _source_line(f: Offre | Notion, style: Style) -> str:
    line = t("source", style, titre=f.source.titre, date=f.source.date)
    if f.source.url:
        line += f" — {f.source.url}"
    if f.fictif:
        line += " " + t("fictif", style)
    return line


def _summary(f: Offre | Notion, style: Style) -> str:
    return getattr(f, _SUMMARY_FIELD[style])


def _offer_block(o: Offre, style: Style) -> str:
    return f"• {o.nom} — {o.institution}\n  {_summary(o, style)}\n  {_source_line(o, style)}"


def _notion_block(n: Notion, style: Style) -> str:
    head = f"{n.titre}\n" if style in ("fr", "en") else ""
    return f"{head}{_summary(n, style)}\n{_source_line(n, style)}"


def _fictif_ids(fiches) -> list[str]:
    return [f.id for f in fiches if f.fictif]


def _narrow_hints(tied: list[Offre], need: Need) -> list[str]:
    hints = []
    if need.montant_total_dt is None and need.montant_mensuel_dt is None and any(
            o.montant_min_dt is not None or o.montant_max_dt is not None or o.cout_mensuel_dt is not None for o in tied):
        hints.append("montant")
    if need.profil is None and any(o.public_cible for o in tied):
        hints.append("profil")
    if need.age is None and any(o.conditions.age_min is not None or o.conditions.age_max is not None for o in tied):
        hints.append("age")
    if need.region is None and any(o.conditions.regions for o in tied):
        hints.append("region")
    if need.sous_type is None and len({o.type for o in tied}) > 1:
        hints.append("sous_type")
    return hints or ["situation"]


# ------------------------------------------------------------------ replies

class Plan(BaseModel):
    """What a reply shows, decided by code — identical for the template and for a model reply."""
    shown: list[Offre]
    tie: int = 0  # 3+ offers tied at the top: two shown "sans ordre de préférence"
    hints: list[str] = Field(default_factory=list)  # HINT_LABELS keys that would separate a tie
    others: int = 0  # weaker matches not shown


def plan(pack: FactsPack) -> Plan:
    offers = pack.offers
    if pack.ex_aequo >= 3:
        return Plan(shown=offers[:2], tie=pack.ex_aequo, hints=_narrow_hints(offers[:pack.ex_aequo], pack.need))
    shown = offers[:2] if pack.ex_aequo == 2 else offers[:1]
    return Plan(shown=shown, others=len(offers) - len(shown))


def from_facts(pack: FactsPack, style: Style) -> Reply:
    if pack.notions:
        return notion_reply(pack.notions, style, categorie=None)
    p = plan(pack)
    lines: list[str] = []
    if style == "en":
        lines.append(t("en_note", style))
    if p.tie:
        lines.append(t("intro_tie", style, n=p.tie))
        lines += [_offer_block(o, style) for o in p.shown]
        lines.append(t("narrow", style, hints=", ".join(HINT_LABELS[style][h] for h in p.hints)))
    else:
        lines.append(t("intro_2" if len(p.shown) == 2 else "intro_1", style))
        lines += [_offer_block(o, style) for o in p.shown]
        if p.others:
            lines.append(t("others", style, n=p.others))
    lines.append(t("disclaimer", style))
    return Reply(reply_text="\n\n".join(lines), offer_ids=[o.id for o in p.shown], fictif_ids=_fictif_ids(p.shown))


def compose(pack: FactsPack, style: Style, body: str, categorie: Optional[Categorie] = None) -> Reply:
    """A model-written body inside the code-owned frame: the ids, a source line per fiche (with the fictitious
    marker), the disclaimer and the buttons never depend on what the model wrote."""
    if pack.notions:
        lines = [body.strip()] + [_source_line(n, style) for n in pack.notions]
        choices: list[str] = []
        if categorie:
            lines.append(t("notion_follow", style))
            choices = [TYPE_LABELS[style][categorie]]
        return Reply(reply_text="\n\n".join(lines), notion_ids=[n.id for n in pack.notions], choices=choices,
                     fictif_ids=_fictif_ids(pack.notions))
    shown = plan(pack).shown
    lines = [body.strip()] + [f"• {o.nom} — {o.institution}\n  {_source_line(o, style)}" for o in shown]
    lines.append(t("disclaimer", style))
    return Reply(reply_text="\n\n".join(lines), offer_ids=[o.id for o in shown], fictif_ids=_fictif_ids(shown))


def notion_reply(notions: list[Notion], style: Style, categorie: Optional[Categorie]) -> Reply:
    lines = [_notion_block(n, style) for n in notions]
    choices: list[str] = []
    if categorie:
        lines.append(t("notion_follow", style))
        choices = [TYPE_LABELS[style][categorie]]
    return Reply(reply_text="\n\n".join(lines), notion_ids=[n.id for n in notions],
                 choices=choices, fictif_ids=_fictif_ids(notions))


def question(key: str, style: Style, *, periodicite: Optional[str] = None,
             show_fictitious: bool = True) -> Reply:
    if key == "type":
        return Reply(reply_text=t("q_type", style), choices=type_choices(style))
    if key == "par_mois":
        periode = PERIOD_LABELS[style].get(periodicite or "", periodicite or "")
        return Reply(reply_text=t("q_par_mois", style, periode=periode))
    if key == "assurance_quoi":
        # Offer only the protections the catalogue actually has: a button must never promise a missing product.
        present = {k for o in load_offres() if o.categorie == "assurance" and (show_fictitious or not o.fictif)
                   for k in SOUS_TYPE_LABELS["fr"] if k in o.type}
        return Reply(reply_text=t("q_assurance_quoi", style),
                     choices=[v for k, v in SOUS_TYPE_LABELS[style].items() if k in present])
    if key in ("montant_credit", "montant_epargne"):
        return Reply(reply_text=t("q_" + key, style), choices=amount_choices(key, style, show_fictitious))
    return Reply(reply_text=t("q_" + key, style))


_AMOUNT_STEPS = {"montant_credit": (500, 1000, 3000, 5000, 10000, 20000, 50000),
                 "montant_epargne": (10, 20, 50, 100, 200, 500)}
_CURRENCY: dict[Style, str] = {"fr": "DT", "en": "DT", "ar": "دينار", "arabizi": "dinar"}


def amount_choices(key: str, style: Style, show_fictitious: bool = True) -> list[str]:
    """Up to three amount buttons, each one matching at least one visible offer (same filter as a typed answer).
    The label is sent back as the next message and read by discovery.consume_answer against this question."""
    categorie, slot = ("credit", "montant_total_dt") if key == "montant_credit" else ("epargne", "montant_mensuel_dt")
    fits = [v for v in _AMOUNT_STEPS[key]
            if filter_offres(Need(type=categorie, **{slot: float(v)}), show_fictitious=show_fictitious)]
    picks = fits if len(fits) <= 3 else [fits[0], fits[len(fits) // 2], fits[-1]]
    return [f"{v} {_CURRENCY[style]}" for v in picks]


_OR: dict[Style, str] = {"fr": " ou ", "en": " or ", "ar": " ولا ", "arabizi": " walla "}


def format_dt(value: float, style: Style) -> str:
    """"2 000 000 DT": spaces group the thousands (amounts.bare_amount reads the label back unchanged)."""
    n = f"{value:,.0f}" if float(value).is_integer() else f"{value:,.3f}"
    return n.replace(",", " ") + " " + _CURRENCY[style]


def confirm_amount(alternatives: list[float], style: Style) -> Reply:
    """One button per reading of an ambiguous amount; the visitor's pick is read by discovery.consume_answer."""
    labels = [format_dt(v, style) for v in alternatives]
    return Reply(reply_text=t("q_confirm_montant", style, options=_OR[style].join(labels)), choices=labels)


def simple(key: str, style: Style, with_type_choices: bool = False) -> Reply:
    return Reply(reply_text=t(key, style), choices=type_choices(style) if with_type_choices else [])


def describe_offer(o: Offre, style: Style) -> Reply:
    lines = ([t("en_note", style)] if style == "en" else []) + [t("context_intro", style), _offer_block(o, style), t("disclaimer", style)]
    return Reply(reply_text="\n\n".join(lines), offer_ids=[o.id], fictif_ids=_fictif_ids([o]))


def apology(style: Style) -> Reply:
    return Reply(reply_text=t("apology", style))
