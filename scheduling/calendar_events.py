"""Events for the tutor's FullCalendar view: lessons, open hours and time off."""

from datetime import datetime, timedelta

from django.urls import reverse
from django.utils import timezone

from .models import BookingSettings, Lesson, TimeOff, WeeklyAvailability


def lesson_event(lesson: Lesson) -> dict:
    return {
        "id": str(lesson.pk),
        "title": lesson.attendee_name + (" · trial" if lesson.kind == Lesson.Kind.TRIAL else ""),
        "start": lesson.start.isoformat(),
        "end": lesson.end.isoformat(),
        "url": reverse("tutor_lesson", args=[lesson.pk]),
        "className": f"lesson-event kind-{lesson.kind}",
        "extendedProps": {"kind": lesson.kind},
    }


def background(start: datetime, end: datetime, css: str, title: str = "") -> dict:
    return {
        "start": start.isoformat(), "end": end.isoformat(), "display": "background",
        "className": css, "title": title, "editable": False,
    }


class TutorCalendarEvents:
    def __init__(self, start: datetime, end: datetime):
        self.start, self.end = start, end
        self.tz = BookingSettings.load().zone

    def all(self) -> list[dict]:
        return self.lessons() + self.open_hours() + self.time_off()

    def lessons(self) -> list[dict]:
        lessons = Lesson.objects.scheduled().overlapping(self.start, self.end).select_related("student", "prospect")
        return [lesson_event(lesson) for lesson in lessons]

    def time_off(self) -> list[dict]:
        blocks = TimeOff.objects.filter(start__lt=self.end, end__gt=self.start)
        return [background(b.start, b.end, "time-off", b.reason or "Time off") for b in blocks]

    def open_hours(self) -> list[dict]:
        blocks = list(WeeklyAvailability.objects.all())
        return [self._open(day, b) for day in self._days() for b in blocks if b.weekday == day.weekday()]

    def _open(self, day, block) -> dict:
        start = datetime.combine(day, block.start_time, tzinfo=self.tz)
        return background(start, datetime.combine(day, block.end_time, tzinfo=self.tz), "open-hours")

    def _days(self):
        day, last = timezone.localdate(self.start, self.tz), timezone.localdate(self.end, self.tz)
        while day <= last:
            yield day
            day += timedelta(days=1)


def visible_hours(default=("07:00", "21:00")) -> tuple[str, str]:
    """The tutor's calendar shows from an hour before the earliest open hour to an hour after the latest."""
    blocks = WeeklyAvailability.objects.all()
    if not blocks:
        return default
    first = min(b.start_time for b in blocks).hour
    last = max(b.end_time for b in blocks)
    return f"{max(0, first - 1):02d}:00", f"{min(24, last.hour + 1 + bool(last.minute)):02d}:00"
