from django.contrib import admin

from .models import DemoClaim


@admin.register(DemoClaim)
class DemoClaimAdmin(admin.ModelAdmin):
    list_display = ("reference", "contract", "claim_type", "incident_date", "status", "created_at")
    list_filter = ("status",)
    fields = ("contract", "claim_type", "incident_date", "description", "photo", "status", "admin_note")
