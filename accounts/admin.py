from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("username", "display_name", "role", "email", "last_login", "is_active")
    list_filter = ("role", "is_active")
    fieldsets = BaseUserAdmin.fieldsets + (("Tutoring", {"fields": ("role", "display_name", "notes")}),)
    add_fieldsets = BaseUserAdmin.add_fieldsets + (("Tutoring", {"fields": ("role", "display_name")}),)
