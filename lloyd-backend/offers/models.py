from django.db import models


class Provider(models.Model):
    """Institution qui porte une offre : IMF, banque ou assureur."""

    class Kind(models.TextChoices):
        MICROFINANCE = "microfinance", "Institution de microfinance"
        BANK = "bank", "Banque"
        INSURER = "insurer", "Assureur"
        OTHER = "other", "Autre"

    name = models.CharField("nom", max_length=150, unique=True)
    slug = models.SlugField(max_length=150, unique=True)
    kind = models.CharField("type", max_length=20, choices=Kind.choices, default=Kind.OTHER)
    website = models.URLField("site web", blank=True)
    is_active = models.BooleanField("actif", default=True)

    class Meta:
        verbose_name = "institution"
        verbose_name_plural = "institutions"
        ordering = ["name"]

    def __str__(self):
        return self.name


class Offer(models.Model):
    """Une fiche du catalogue : credit, assurance ou epargne."""

    class OfferType(models.TextChoices):
        CREDIT = "credit", "Crédit"
        INSURANCE = "insurance", "Assurance"
        SAVINGS = "savings", "Épargne"

    class Status(models.TextChoices):
        ACTIVE = "active", "Actif"
        TO_VERIFY = "to_verify", "À vérifier"
        PROBABLY_CLOSED = "probably_closed", "Probablement clos"

    class SourceType(models.TextChoices):
        OFFICIAL = "official", "Site officiel"
        PRESS = "press", "Presse"

    # Identifiant stable de la fiche (le champ "id" du JSON), utilise par le chatbot.
    slug = models.SlugField(max_length=100, unique=True)
    provider = models.ForeignKey(Provider, on_delete=models.PROTECT, related_name="offers", verbose_name="institution")
    name = models.CharField("produit", max_length=200)
    offer_type = models.CharField("type", max_length=20, choices=OfferType.choices)
    description = models.TextField(blank=True)

    # Montants en dinars tunisiens (3 decimales : millimes).
    amount_min = models.DecimalField("montant min (DT)", max_digits=12, decimal_places=3, null=True, blank=True)
    amount_max = models.DecimalField("montant max (DT)", max_digits=12, decimal_places=3, null=True, blank=True)
    max_duration_months = models.PositiveIntegerField("durée max (mois)", null=True, blank=True)
    grace_period = models.CharField("différé", max_length=100, blank=True)
    cost = models.TextField("coût, tel que publié", blank=True)
    coverage = models.TextField("couverture (assurance)", blank=True)

    target_audiences = models.JSONField("publics visés", default=list, blank=True)
    conditions = models.JSONField("conditions (texte source)", default=list, blank=True)
    required_documents = models.JSONField("documents", default=list, blank=True)
    processing_time = models.CharField("délai de traitement", max_length=200, blank=True)

    # Tracabilite : aucune information sans source.
    source_url = models.URLField("source", max_length=500)
    source_type = models.CharField("type de source", max_length=20, choices=SourceType.choices)
    info_date = models.DateField("date de l'information", null=True, blank=True)
    checked_on = models.DateField("consulté le")
    status = models.CharField("statut", max_length=20, choices=Status.choices, default=Status.TO_VERIFY)
    notes = models.TextField(blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "offre"
        verbose_name_plural = "offres"
        ordering = ["provider__name", "name"]
        constraints = [
            models.CheckConstraint(
                condition=models.Q(amount_min__isnull=True)
                | models.Q(amount_max__isnull=True)
                | models.Q(amount_min__lte=models.F("amount_max")),
                name="offer_amount_min_lte_max",
            ),
        ]

    def __str__(self):
        return f"{self.name} ({self.provider})"


class EligibilityRule(models.Model):
    """Regle d'eligibilite structuree, evaluable par le moteur de recommandation.

    Chaque regle porte une phrase lisible (label) pour expliquer une decision.
    """

    class Criterion(models.TextChoices):
        AGE = "age", "Âge"
        RESIDENCY = "residency", "Nationalité ou séjour"
        EXISTING_CLIENT = "existing_client", "Déjà client de l'institution"
        DISABILITY = "disability", "Situation de handicap"
        GENDER = "gender", "Genre"
        REGION = "region", "Région"
        SEGMENT = "segment", "Profil (agriculteur, commerçant...)"

    class Operator(models.TextChoices):
        EQ = "eq", "égal à"
        IN = "in", "parmi"
        GTE = "gte", "supérieur ou égal à"
        LTE = "lte", "inférieur ou égal à"
        BETWEEN = "between", "entre"

    offer = models.ForeignKey(Offer, on_delete=models.CASCADE, related_name="rules", verbose_name="offre")
    criterion = models.CharField("critère", max_length=30, choices=Criterion.choices)
    operator = models.CharField("opérateur", max_length=10, choices=Operator.choices)
    # eq: valeur simple ; in: liste ; gte/lte: nombre ; between: [min, max].
    value = models.JSONField("valeur")
    label = models.CharField("explication", max_length=255)
    is_mandatory = models.BooleanField("obligatoire", default=True)

    class Meta:
        verbose_name = "règle d'éligibilité"
        verbose_name_plural = "règles d'éligibilité"
        ordering = ["offer", "criterion"]

    def __str__(self):
        return f"{self.offer.slug} : {self.label}"
