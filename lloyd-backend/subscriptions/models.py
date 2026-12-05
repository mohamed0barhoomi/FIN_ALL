"""Demandes de contact, contrats et notifications de DEMONSTRATION.

Aucun contrat reel n'est emis : les prix ne sont pas publies et seule la compagnie
peut accepter un client. Tout ce qui est "demo" porte le libelle DEMO_LABEL.
"""
from django.db import models, transaction
from django.utils import timezone

DEMO_LABEL = "Démonstration – aucun contrat réel"


class StatusTrackingModel(models.Model):
    """Memorise le statut charge pour detecter un changement a l'enregistrement."""

    class Meta:
        abstract = True

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._loaded_status = self.status if self.pk else None

    def status_changed(self):
        return self._loaded_status != self.status


class ContactRequest(StatusTrackingModel):
    class Status(models.TextChoices):
        NEW = "new", "Nouvelle"
        CONTACTED = "contacted", "Client contacté"
        ACCEPTED = "accepted", "Acceptée par l'agence (démo)"
        CLOSED = "closed", "Clôturée"

    client = models.ForeignKey("accounts.ClientProfile", on_delete=models.CASCADE, related_name="contact_requests")
    product = models.ForeignKey("offers.Product", on_delete=models.PROTECT, related_name="contact_requests")
    agency = models.ForeignKey("offers.Agency", on_delete=models.SET_NULL, null=True, blank=True, related_name="contact_requests")
    preferred_time = models.CharField("moment préféré", max_length=100, blank=True)
    message = models.TextField(blank=True)
    consent_given = models.BooleanField("consentement", default=False)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.NEW, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "demande de contact"
        verbose_name_plural = "demandes de contact"
        ordering = ["-created_at"]

    def __str__(self):
        return f"Demande #{self.pk} — {self.client} — {self.product.name}"

    def save(self, *args, **kwargs):
        changed = self.status_changed()
        with transaction.atomic():
            super().save(*args, **kwargs)
            if changed:
                notify(self.client, NOTIFY_TEXT["contact"][self.status].format(product=self.product.name), "contact_request", self.pk)
                if self.status == self.Status.ACCEPTED and not hasattr(self, "contract"):
                    DemoContract.objects.create(contact_request=self, client=self.client, product=self.product)
        self._loaded_status = self.status


class DemoContract(StatusTrackingModel):
    class Status(models.TextChoices):
        ACTIVE = "active", "Actif (démo)"
        ENDED = "ended", "Terminé (démo)"

    contact_request = models.OneToOneField(ContactRequest, on_delete=models.CASCADE, related_name="contract", null=True, blank=True)
    client = models.ForeignKey("accounts.ClientProfile", on_delete=models.CASCADE, related_name="demo_contracts")
    product = models.ForeignKey("offers.Product", on_delete=models.PROTECT, related_name="demo_contracts")
    variant_name = models.CharField("formule", max_length=255, blank=True)
    start_date = models.DateField(default=timezone.localdate)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "contrat (démo)"
        verbose_name_plural = "contrats (démo)"
        ordering = ["-created_at"]

    @property
    def reference(self):
        return f"DEMO-{self.pk:05d}" if self.pk else None

    def __str__(self):
        return f"{self.reference} — {self.product.name}"

    def save(self, *args, **kwargs):
        changed = self.status_changed()
        super().save(*args, **kwargs)
        if changed:
            notify(self.client, NOTIFY_TEXT["contract"][self.status].format(ref=self.reference, product=self.product.name),
                   "demo_contract", self.pk)
        self._loaded_status = self.status


class Notification(models.Model):
    client = models.ForeignKey("accounts.ClientProfile", on_delete=models.CASCADE, related_name="notifications")
    message = models.CharField(max_length=500)
    kind = models.CharField(max_length=30)
    object_id = models.PositiveBigIntegerField(null=True, blank=True)
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "notification"
        verbose_name_plural = "notifications"
        ordering = ["-created_at", "-id"]

    def __str__(self):
        return self.message


NOTIFY_TEXT = {
    "contact": {
        "new": "Votre demande de contact pour « {product} » a bien été enregistrée.",
        "contacted": "Un conseiller a pris en charge votre demande pour « {product} ».",
        "accepted": "Votre demande pour « {product} » a été acceptée par l'agence (démonstration).",
        "closed": "Votre demande pour « {product} » est clôturée.",
    },
    "contract": {
        "active": "Contrat {ref} « {product} » actif (démonstration – aucun contrat réel).",
        "ended": "Contrat {ref} « {product} » terminé (démonstration).",
    },
    "claim": {
        "declared": "Sinistre {ref} déclaré (démonstration).",
        "documents_required": "Sinistre {ref} : des documents complémentaires sont demandés (démonstration).",
        "under_review": "Sinistre {ref} en cours d'examen (démonstration).",
        "closed": "Sinistre {ref} clôturé (démonstration).",
    },
}


def deliver_externally(notification):
    """Point d'extension unique pour un envoi SMS, WhatsApp ou e-mail.

    Volontairement vide : aucun fournisseur n'est branche dans la demo.
    """
    return None


def notify(client, message, kind, object_id=None):
    notification = Notification.objects.create(client=client, message=message, kind=kind, object_id=object_id)
    deliver_externally(notification)
    return notification
