from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.shortcuts import redirect

from .impersonation import Impersonation
from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "display_name", "role", "email", "last_login", "is_active")
    list_filter = ("role", "is_active")
    fieldsets = BaseUserAdmin.fieldsets + (("Tutoring", {"fields": ("role", "display_name", "notes")}),)
    add_fieldsets = BaseUserAdmin.add_fieldsets + (("Tutoring", {"fields": ("role", "display_name")}),)
    actions = ["impersonate"]

    @admin.action(description="Sign in as this student (select one)")
    def impersonate(self, request, queryset):
        student = queryset.first() if queryset.count() == 1 else None
        if student is None or not Impersonation.can_start(request.user, student):
            self.message_user(request, "Select exactly one active student account.", messages.ERROR)
            return None
        Impersonation.start(request, student)
        messages.info(request, f"You're now viewing the site as {student.name}.")
        return redirect("home")
