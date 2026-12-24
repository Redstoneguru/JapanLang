from django.contrib import admin

from .models import FollowUp, FunnelCount, Lead, NudgeState


@admin.register(Lead)
class LeadAdmin(admin.ModelAdmin):
    list_display = ("email", "first_name", "guide", "confirmed_at", "marketing_consent", "consent_pending", "utm_source", "created_at")
    list_filter = ("guide", "marketing_consent", "utm_source")
    search_fields = ("email", "first_name")
    readonly_fields = ("token", "created_at", "confirmed_at", "consent_at")


@admin.register(FunnelCount)
class FunnelCountAdmin(admin.ModelAdmin):
    list_display = ("day", "event", "utm_source", "utm_campaign", "count")
    list_filter = ("event", "utm_source")
    date_hierarchy = "day"


@admin.register(NudgeState)
class NudgeStateAdmin(admin.ModelAdmin):
    list_display = ("user", "shown_on", "shown_kind", "bar_closed_at", "milestones")
    search_fields = ("user__email", "user__username")


@admin.register(FollowUp)
class FollowUpAdmin(admin.ModelAdmin):
    list_display = ("email_key", "last_day", "sent_count", "last_sent_at", "ending", "ended_at", "created_at")
    list_filter = ("ending", "last_day")
    search_fields = ("email_key",)
    readonly_fields = ("created_at",)
