from django.contrib import admin

from .models import Card, CardNote, CardState, Deck, Review, StudySession


class CardInline(admin.TabularInline):
    model = Card
    extra = 1
    fields = ("front", "reading", "back", "notes", "position", "is_active")


@admin.register(Deck)
class DeckAdmin(admin.ModelAdmin):
    list_display = ("title", "category", "is_library", "owner", "updated_at")
    list_filter = ("is_library", "category")
    search_fields = ("title", "description")
    inlines = [CardInline]


@admin.register(Card)
class CardAdmin(admin.ModelAdmin):
    list_display = ("front", "reading", "back", "deck", "is_active")
    list_filter = ("deck", "is_active")
    search_fields = ("front", "reading", "back")


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("reviewed_at", "student", "card", "rating", "reading_shown", "response_ms", "interval_after")
    list_filter = ("rating", "reading_shown", "student", "deck")
    date_hierarchy = "reviewed_at"
    raw_id_fields = ("card", "session")


@admin.register(CardState)
class CardStateAdmin(admin.ModelAdmin):
    list_display = ("student", "card", "fsrs_state", "stability", "difficulty", "lapses", "due_at")
    list_filter = ("student", "fsrs_state")
    raw_id_fields = ("card",)


@admin.register(StudySession)
class StudySessionAdmin(admin.ModelAdmin):
    list_display = ("started_at", "student", "deck", "mode", "ended_at")
    list_filter = ("student",)


@admin.register(CardNote)
class CardNoteAdmin(admin.ModelAdmin):
    list_display = ("student", "card", "updated_at")
    list_filter = ("student",)
    search_fields = ("text", "card__front")
    raw_id_fields = ("card",)
