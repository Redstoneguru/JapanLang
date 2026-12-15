from django.contrib import admin

from .models import FunnelCount, Lead


@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = ("email", "first_name", "guide", "confirmed_at", "marketing_consent", "consent_pending", "utm_source", "created_at")
    list_filter = ("guide", "marketing_consent", "utm_source")
    search_fields = ("email", "first_name")
    readonly_fields = ("token", "created_at", "confirmed_at", "consent_at")


@admin.register(FunnelCount)
class FunnelCountAdmin(admin.ModelAdmin):
    list_display = ("day", "event", "count")
    list_filter = ("event",)
    date_hierarchy = "day"
