from django.contrib import admin

from .models import Agency, Company, Intermediary, Product, ProductVariant, SourceCheck


@admin.register(Company)
class CompanyAdmin(admin.ModelAdmin):
    list_display = ("ftusa_order", "name", "products_status", "status", "website")
    list_filter = ("products_status", "status")
    search_fields = ("name", "code", "legal_name")


class VariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 0
    fields = ("position", "name", "coverages_published")


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ("name", "company", "category", "segment_published", "is_microinsurance", "status")
    list_filter = ("category", "is_microinsurance", "is_takaful", "status", "company")
    search_fields = ("name", "code", "description")
    inlines = [VariantInline]


@admin.register(Agency)
class AgencyAdmin(admin.ModelAdmin):
    list_display = ("name", "company", "agency_type", "governorate", "locality", "location_precision", "status")
    list_filter = ("company", "agency_type", "governorate", "location_precision", "status")
    search_fields = ("name", "code", "address", "locality")


@admin.register(Intermediary)
class IntermediaryAdmin(admin.ModelAdmin):
    list_display = ("name", "intermediary_type", "governorate", "status")
    list_filter = ("intermediary_type", "governorate", "status")
    search_fields = ("name", "address")


@admin.register(SourceCheck)
class SourceCheckAdmin(admin.ModelAdmin):
    list_display = ("url", "result", "consulted_on", "reuse_permission")
    list_filter = ("result",)
