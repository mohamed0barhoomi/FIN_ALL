from django.contrib.auth.models import AbstractUser, UserManager
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models


class Role(models.TextChoices):
    CLIENT = "client", "Client"
    AGENT = "agent", "Agent"
    ASSUREUR = "assureur", "Assureur"
    ADMIN = "admin", "Administrateur"


class CustomUserManager(UserManager):
    def create_superuser(self, username, email=None, password=None, **extra_fields):
        # Un superutilisateur cree par createsuperuser a le role admin.
        extra_fields.setdefault("role", Role.ADMIN)
        return super().create_superuser(username, email, password, **extra_fields)


class User(AbstractUser):
    role = models.CharField("rôle", max_length=20, choices=Role.choices, default=Role.CLIENT)
    phone = models.CharField("téléphone", max_length=20, unique=True, null=True, blank=True)
    region = models.CharField("région", max_length=100, blank=True)
    consent_given = models.BooleanField("consentement donné", default=False)
    consent_date = models.DateTimeField("date du consentement", null=True, blank=True)

    objects = CustomUserManager()

    class Meta:
        verbose_name = "utilisateur"
        verbose_name_plural = "utilisateurs"

    def save(self, *args, **kwargs):
        # Un telephone vide est stocke NULL : plusieurs utilisateurs sans
        # telephone ne violent pas la contrainte d'unicite.
        if not self.phone:
            self.phone = None
        super().save(*args, **kwargs)

    def __str__(self):
        return self.username


def normalize_phone(raw):
    """Forme unique d'un numero : +216XXXXXXXX pour un numero tunisien.

    "20 000 000", "20-000-000", "0021620000000" et "+216 20 000 000"
    donnent tous "+21620000000". Un numero etranger garde son indicatif.
    """
    phone = "".join(ch for ch in str(raw).strip() if ch.isdigit() or ch == "+")
    if phone.startswith("00"):
        phone = "+" + phone[2:]
    if len(phone) == 8 and phone.isdigit():
        phone = "+216" + phone
    return phone


phone_validator = RegexValidator(
    r"^\+\d{8,15}$",
    "Numéro invalide : 8 chiffres tunisiens, ou un indicatif international suivi du numéro.",
)


class ClientProfile(models.Model):
    """Client final de la plateforme, identifie par son telephone (pas de compte ni de mot de passe)."""

    class IncomeFrequency(models.TextChoices):
        WEEKLY = "weekly", "Hebdomadaire"
        MONTHLY = "monthly", "Mensuel"
        SEASONAL = "seasonal", "Saisonnier"
        IRREGULAR = "irregular", "Irrégulier"

    phone = models.CharField("téléphone", max_length=20, unique=True, validators=[phone_validator])
    full_name = models.CharField("nom complet", max_length=150)
    region = models.CharField("région", max_length=100)
    activity = models.CharField("activité", max_length=150)
    monthly_income = models.DecimalField(
        "revenu mensuel (DT)", max_digits=12, decimal_places=3, null=True, blank=True,
        validators=[MinValueValidator(0)],
    )
    income_frequency = models.CharField("fréquence des revenus", max_length=20, choices=IncomeFrequency.choices)
    consent_given = models.BooleanField("consentement donné", default=False)
    created_at = models.DateTimeField("créé le", auto_now_add=True)

    class Meta:
        verbose_name = "profil client"
        verbose_name_plural = "profils clients"
        ordering = ["-created_at"]

    def save(self, *args, **kwargs):
        self.phone = normalize_phone(self.phone)
        super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.full_name} ({self.phone})"
