from django.contrib import admin

from .models import EmailProblem


@admin.register(EmailProblem)
class EmailProblemAdmin(admin.ModelAdmin):
    list_display = ("email", "kind", "description", "occurred_at")
    list_filter = ("kind",)
    search_fields = ("email",)
