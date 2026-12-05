from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import ClientProfile, User

PROFILE_FIELDS = ("role", "phone", "region", "consent_given", "consent_date")


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    fieldsets = BaseUserAdmin.fieldsets + (
        ("Profil FinAll", {"fields": PROFILE_FIELDS}),
    )
    add_fieldsets = BaseUserAdmin.add_fieldsets + (
        ("Profil FinAll", {"fields": ("role", "phone", "region")}),
    )
    list_display = ("username", "email", "role", "phone", "region", "consent_given", "is_staff")
    list_filter = BaseUserAdmin.list_filter + ("role", "consent_given")
    search_fields = BaseUserAdmin.search_fields + ("phone",)


@admin.register(ClientProfile)
class ClientProfileAdmin(admin.ModelAdmin):
    list_display = ("full_name", "phone", "region", "activity", "monthly_income", "income_frequency", "consent_given", "created_at")
    list_filter = ("income_frequency", "consent_given", "region")
    search_fields = ("full_name", "phone", "activity")
    readonly_fields = ("created_at",)
