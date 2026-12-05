"""Catalogue assurance et micro-assurance en Tunisie.

Chaque enregistrement vient des fichiers JSON de data/assurance/ (phase 2).
Les champs utilises pour filtrer sont types ; l'enregistrement source complet
est garde tel quel dans `raw`, pour pouvoir verifier la base valeur par valeur.
Aucune valeur n'est inventee : une information non publiee reste NULL.
"""
from django.db import models


class Status(models.TextChoices):
    VERIFIED = "verified", "Vérifié"
    TO_VERIFY = "to verify", "À vérifier"
    INCOMPLETE = "incomplete", "Incomplet"


GOVERNORATES = [
    "Ariana", "Béja", "Ben Arous", "Bizerte", "Gabès", "Gafsa", "Jendouba", "Kairouan",
    "Kasserine", "Kébili", "Le Kef", "La Manouba", "Mahdia", "Médenine", "Monastir", "Nabeul",
    "Sfax", "Sidi Bouzid", "Siliana", "Sousse", "Tataouine", "Tozeur", "Tunis", "Zaghouan",
]


class Category(models.TextChoices):
    VEHICLE = "vehicle", "Automobile et véhicules"
    PROPERTY = "property", "Habitation et biens"
    HEALTH = "health", "Santé"
    LIFE = "life", "Vie, épargne et prévoyance"
    ACCIDENT = "accident", "Accidents et protection"
    AGRICULTURAL = "agricultural", "Agricole"
    CREDIT_LIFE = "credit-life", "Assurance liée à un prêt"
    OTHER = "other", "Autres assurances"


class Segment(models.TextChoices):
    PARTICULIERS = "particuliers", "Particuliers"
    PROFESSIONNELS = "professionnels", "Professionnels et artisans"
    ENTREPRISES = "entreprises", "Entreprises"
    AGRICULTEURS = "agriculteurs", "Agriculteurs"
    ASSOCIATIONS = "associations", "Associations et corporations"


class TraceableModel(models.Model):
    """Champs de tracabilite communs a tous les enregistrements collectes."""

    sources = models.JSONField("sources", default=list, blank=True)
    conflicts = models.JSONField("conflits signalés", default=list, blank=True)
    notes = models.JSONField("notes", default=list, blank=True)
    missing_fields = models.JSONField("champs manquants", default=list, blank=True)
    status = models.CharField("statut", max_length=20, choices=Status.choices, db_index=True)
    raw = models.JSONField("enregistrement source complet", default=dict, blank=True)
    imported_at = models.DateTimeField("importé le", auto_now=True)

    class Meta:
        abstract = True

    @property
    def source_url(self):
        return self.sources[0]["url"] if self.sources else None

    @property
    def consulted_on(self):
        return self.sources[0].get("consulted_on") if self.sources else None


class Company(TraceableModel):
    class ProductsStatus(models.TextChoices):
        LISTED = "listed", "Produits référencés"
        NOT_LISTED = "not_listed", "Produits non référencés"

    code = models.CharField("identifiant", max_length=100, unique=True)
    ftusa_order = models.PositiveIntegerField("ordre FTUSA", null=True, blank=True)
    name = models.CharField("nom publié", max_length=200)
    name_normalized = models.CharField(max_length=200, blank=True)
    legal_name = models.CharField("raison sociale", max_length=255, null=True, blank=True)
    legal_form = models.CharField("forme juridique", max_length=150, null=True, blank=True)
    head_office_address = models.TextField("siège", null=True, blank=True)
    governorate = models.CharField("gouvernorat du siège", max_length=50, null=True, blank=True)
    phones = models.JSONField("téléphones", default=list, blank=True)
    fax = models.JSONField(default=list, blank=True)
    email = models.CharField(max_length=255, null=True, blank=True)
    website = models.CharField("site web", max_length=255, null=True, blank=True)
    activity_published = models.TextField("activité publiée", null=True, blank=True)
    collection_state = models.TextField("état de la collecte", blank=True)
    terms_check = models.TextField("conditions d'utilisation du site", null=True, blank=True)
    products_status = models.CharField(max_length=20, choices=ProductsStatus.choices, default=ProductsStatus.LISTED)
    not_listed_reason = models.CharField("raison", max_length=255, null=True, blank=True)

    class Meta:
        verbose_name = "compagnie d'assurance"
        verbose_name_plural = "compagnies d'assurance"
        # Les 24 compagnies FTUSA dans leur ordre officiel, puis les autres organismes.
        ordering = [models.F("ftusa_order").asc(nulls_last=True), "name"]

    def __str__(self):
        return self.name


class Product(TraceableModel):
    code = models.CharField("identifiant", max_length=150, unique=True)
    company = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="products", verbose_name="compagnie")
    name = models.CharField("produit", max_length=255)
    name_normalized = models.CharField(max_length=255, blank=True)
    category = models.CharField("catégorie", max_length=30, choices=Category.choices, db_index=True)
    subcategory_published = models.CharField(max_length=255, null=True, blank=True)
    segment_published = models.CharField("cible publiée", max_length=255, blank=True)
    # Codes de Segment deduits du libelle publie (voir import_assurance.segments_from_published).
    segments = models.JSONField("cibles", default=list, blank=True)
    is_microinsurance = models.BooleanField("micro-assurance", default=False, db_index=True)
    is_takaful = models.BooleanField("takaful", default=False)
    description = models.TextField(null=True, blank=True)
    coverages = models.JSONField("garanties", default=list, blank=True)
    optional_coverages = models.JSONField("garanties optionnelles", default=list, blank=True)
    exclusions = models.JSONField(null=True, blank=True)
    eligibility = models.TextField("conditions d'éligibilité", null=True, blank=True)
    subscription_documents = models.JSONField("pièces à fournir", default=list, blank=True)
    subscription = models.JSONField("souscription", default=dict, blank=True)
    pricing = models.JSONField("tarif", default=dict, blank=True)
    claims = models.JSONField("sinistres", null=True, blank=True)
    advantages_published = models.JSONField("avantages", default=list, blank=True)
    other_sections_published = models.JSONField("autres sections publiées", null=True, blank=True)
    documents_pdf = models.JSONField("documents PDF", null=True, blank=True)

    class Meta:
        verbose_name = "produit d'assurance"
        verbose_name_plural = "produits d'assurance"
        ordering = [models.F("company__ftusa_order").asc(nulls_last=True), "company__name", "name"]

    def __str__(self):
        return f"{self.name} ({self.company})"


class ProductVariant(models.Model):
    """Formule d'un produit (ex. Formule Standard, Tous risques)."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="variants")
    position = models.PositiveIntegerField(default=0)
    name = models.CharField("formule", max_length=255)
    coverages = models.JSONField("garanties (tableau)", null=True, blank=True)
    coverages_published = models.TextField("garanties (texte)", null=True, blank=True)
    raw = models.JSONField(default=dict, blank=True)

    class Meta:
        verbose_name = "formule"
        verbose_name_plural = "formules"
        ordering = ["product", "position"]

    def __str__(self):
        return self.name


class AgencyType(models.TextChoices):
    AGENCE = "agence", "Agence"
    AGENT = "agent", "Agent général"
    POINT_DE_VENTE = "point de vente", "Point de vente"
    BUREAU_DIRECT = "bureau direct", "Bureau direct"
    CONSEILLER = "conseiller commercial", "Conseiller commercial"
    SUCCURSALE = "succursale", "Succursale"
    ZONE_VIE = "zone vie", "Zone vie"
    EXPERTISE = "centre d'expertise", "Centre d'expertise"
    SERVICES = "centre de services aux assurés", "Centre de services aux assurés"
    SIEGE = "siège social", "Siège social"


class LocatedModel(TraceableModel):
    name = models.CharField("nom", max_length=255)
    name_normalized = models.CharField(max_length=255, blank=True)
    address = models.TextField("adresse", null=True, blank=True)
    postal_code = models.CharField(max_length=10, null=True, blank=True)
    locality = models.CharField("localité publiée", max_length=255, null=True, blank=True)
    governorate = models.CharField("gouvernorat", max_length=50, null=True, blank=True, db_index=True)
    governorate_source = models.CharField(max_length=100, null=True, blank=True)
    phones = models.JSONField("téléphones", default=list, blank=True)
    fax = models.JSONField(default=list, blank=True)
    email = models.CharField(max_length=255, null=True, blank=True)

    class Meta:
        abstract = True


class Agency(LocatedModel):
    class Precision(models.TextChoices):
        EXACT = "exact", "Position publiée"
        LOCALITY = "locality", "Position approximative (centre de la ville)"
        NONE = "none", "Localisation non publiée"

    code = models.CharField("identifiant", max_length=150, unique=True)
    company = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="agencies", verbose_name="compagnie")
    agency_type = models.CharField("type", max_length=50, db_index=True)
    agency_type_published = models.CharField(max_length=150, null=True, blank=True)
    # Coordonnees officielles publiees (NULL si non publiees ou en conflit).
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    # Position approximative de la localite (geocodage OpenStreetMap), jamais melangee aux officielles.
    approx_latitude = models.FloatField(null=True, blank=True)
    approx_longitude = models.FloatField(null=True, blank=True)
    location_precision = models.CharField(max_length=20, choices=Precision.choices, default=Precision.NONE, db_index=True)
    location_source = models.CharField(max_length=100, null=True, blank=True)
    detail_url = models.CharField(max_length=500, null=True, blank=True)
    opening_hours_published = models.TextField(null=True, blank=True)

    class Meta:
        verbose_name = "agence"
        verbose_name_plural = "agences"
        ordering = [models.F("company__ftusa_order").asc(nulls_last=True), "company__name", "governorate", "name"]

    def __str__(self):
        return f"{self.name} ({self.company})"

    @property
    def map_latitude(self):
        return self.latitude if self.latitude is not None else self.approx_latitude

    @property
    def map_longitude(self):
        return self.longitude if self.longitude is not None else self.approx_longitude


class Intermediary(LocatedModel):
    code = models.CharField("identifiant", max_length=150, unique=True)
    company = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="intermediaries_published", verbose_name="publié par",
                                null=True, blank=True)
    linked_companies = models.ManyToManyField(Company, related_name="intermediaries", blank=True)
    intermediary_type = models.CharField("type", max_length=50)
    intermediary_type_published = models.CharField(max_length=150, null=True, blank=True)

    class Meta:
        verbose_name = "intermédiaire"
        verbose_name_plural = "intermédiaires"
        ordering = ["name"]

    def __str__(self):
        return self.name


class SourceCheck(models.Model):
    url = models.CharField(max_length=500)
    result = models.CharField(max_length=100)
    detail = models.TextField(blank=True)
    consulted_on = models.CharField(max_length=20, blank=True)
    clause_published = models.TextField(null=True, blank=True)
    reuse_permission = models.CharField(max_length=255, null=True, blank=True)
    raw = models.JSONField(default=dict, blank=True)

    class Meta:
        verbose_name = "vérification de source"
        verbose_name_plural = "vérifications de sources"
        ordering = ["id"]

    def __str__(self):
        return f"{self.url} — {self.result}"
