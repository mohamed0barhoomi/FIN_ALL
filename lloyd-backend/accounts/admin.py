from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User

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

