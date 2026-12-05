from django.contrib.auth.models import AbstractUser, UserManager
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
