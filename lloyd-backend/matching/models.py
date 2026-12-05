from django.db import models


class RecommendationLog(models.Model):
    """Trace anonyme d'une demande de recommandation (pour les KPI)."""

    client = models.ForeignKey("accounts.ClientProfile", on_delete=models.SET_NULL, null=True, blank=True)
    category = models.CharField(max_length=30, blank=True)
    segment = models.CharField(max_length=30, blank=True)
    governorate = models.CharField(max_length=50, blank=True)
    income_frequency = models.CharField(max_length=20, blank=True)
    result_count = models.PositiveIntegerField(default=0)
    channel = models.CharField(max_length=20, default="web")  # web ou chatbot
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = "demande de recommandation"
        verbose_name_plural = "demandes de recommandation"
        ordering = ["-created_at"]
