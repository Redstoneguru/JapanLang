from django.contrib import admin

from .models import BookingSettings, Lesson, LessonSeries, Prospect, TimeOff, WeeklyAvailability


@admin.register(Lesson)
class LessonAdmin(admin.ModelAdmin):
    list_display = ("start", "attendee_name", "kind", "status", "series")
    list_filter = ("status", "kind", "start")
    date_hierarchy = "start"
    raw_id_fields = ("student", "prospect", "series", "document", "booked_by")


@admin.register(Prospect)
class ProspectAdmin(admin.ModelAdmin):
    list_display = ("name", "email", "created_at", "student")
    search_fields = ("name", "email")


admin.site.register([BookingSettings, LessonSeries, TimeOff, WeeklyAvailability])
