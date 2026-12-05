from django.contrib import admin

from .models import ContactRequest, DemoContract, Notification


@admin.action(description="Marquer « client contacté »")
def mark_contacted(modeladmin, request, queryset):
    for obj in queryset:
        obj.status = ContactRequest.Status.CONTACTED
        obj.save()


@admin.action(description="Marquer « acceptée par l'agence » (crée un contrat de démonstration)")
def mark_accepted(modeladmin, request, queryset):
    for obj in queryset:
        obj.status = ContactRequest.Status.ACCEPTED
        obj.save()


@admin.register(ContactRequest)
class ContactRequestAdmin(admin.ModelAdmin):
    list_display = ("id", "client", "product", "agency", "preferred_time", "status", "created_at")
    list_filter = ("status",)
    search_fields = ("client__phone", "client__full_name", "product__name")
    raw_id_fields = ("product", "agency")
    actions = [mark_contacted, mark_accepted]


@admin.register(DemoContract)
class DemoContractAdmin(admin.ModelAdmin):
    list_display = ("reference", "client", "product", "start_date", "status")
    list_filter = ("status",)
    raw_id_fields = ("product", "contact_request")


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    list_display = ("created_at", "client", "kind", "message", "is_read")
    list_filter = ("kind", "is_read")
