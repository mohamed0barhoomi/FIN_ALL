from django.core.validators import FileExtensionValidator
from django.db import models

from subscriptions.models import NOTIFY_TEXT, StatusTrackingModel, notify


class DemoClaim(StatusTrackingModel):
    """Sinistre declare sur un contrat de demonstration."""

    class Status(models.TextChoices):
        DECLARED = "declared", "Déclaré"
        DOCUMENTS_REQUIRED = "documents_required", "Documents demandés"
        UNDER_REVIEW = "under_review", "En cours d'examen"
        CLOSED = "closed", "Clôturé"

    contract = models.ForeignKey("subscriptions.DemoContract", on_delete=models.CASCADE, related_name="claims")
    claim_type = models.CharField("type de sinistre", max_length=100)
    incident_date = models.DateField("date du sinistre")
    description = models.TextField()
    photo = models.FileField(
        upload_to="demo_claims/%Y/%m/", null=True, blank=True,
        validators=[FileExtensionValidator(["jpg", "jpeg", "png", "webp", "pdf"])],
    )
    status = models.CharField(max_length=30, choices=Status.choices, default=Status.DECLARED, db_index=True)
    admin_note = models.TextField("note de l'agence", blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "sinistre (démo)"
        verbose_name_plural = "sinistres (démo)"
        ordering = ["-created_at"]

    @property
    def reference(self):
        return f"SIN-DEMO-{self.pk:05d}" if self.pk else None

    def __str__(self):
        return f"{self.reference} — {self.claim_type}"

    def save(self, *args, **kwargs):
        changed = self.status_changed()
        super().save(*args, **kwargs)
        if changed:
            notify(self.contract.client, NOTIFY_TEXT["claim"][self.status].format(ref=self.reference), "demo_claim", self.pk)
        self._loaded_status = self.status
