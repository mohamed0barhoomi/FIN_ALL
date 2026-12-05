from django.contrib import admin

from .models import RecommendationLog


@admin.register(RecommendationLog)
class RecommendationLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "category", "segment", "governorate", "income_frequency", "result_count", "channel")
    list_filter = ("category", "governorate", "channel")
