from django.contrib import admin

from .models import EligibilityRule, Offer, Provider


@admin.register(Provider)
class ProviderAdmin(admin.ModelAdmin):
    list_display = ("name", "kind", "website", "is_active")
    list_filter = ("kind", "is_active")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}


class EligibilityRuleInline(admin.TabularInline):
    model = EligibilityRule
    extra = 0


@admin.register(Offer)
class OfferAdmin(admin.ModelAdmin):
    list_display = ("name", "provider", "offer_type", "amount_min", "amount_max", "status", "source_type", "checked_on")
    list_filter = ("offer_type", "status", "source_type", "provider")
    search_fields = ("name", "slug", "description")
    readonly_fields = ("created_at", "updated_at")
    inlines = [EligibilityRuleInline]


@admin.register(EligibilityRule)
class EligibilityRuleAdmin(admin.ModelAdmin):
    list_display = ("offer", "criterion", "operator", "value", "label", "is_mandatory")
    list_filter = ("criterion", "is_mandatory")
    search_fields = ("offer__name", "offer__slug", "label")
