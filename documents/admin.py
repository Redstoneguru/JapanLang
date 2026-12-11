from django.contrib import admin

from .models import Document


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = ("title", "student", "lesson_date", "pinned", "archived", "updated_at")
    list_filter = ("student", "pinned", "archived")
    search_fields = ("title", "text_snapshot")
    readonly_fields = ("text_snapshot", "created_at", "updated_at")
    exclude = ("yjs_state",)
