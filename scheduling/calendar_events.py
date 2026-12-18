"""Events for the tutor's FullCalendar view: lessons, open hours and time off."""

from datetime import datetime, timedelta
from math import ceil

from django.urls import reverse
from django.utils import timezone

from .models import BookingSettings, Lesson, TimeOff, WeeklyAvailability


def lesson_event(lesson: Lesson, now: datetime | None = None) -> dict:
    """A lesson; one that's over is dimmed, and can't be dragged."""
    over = lesson.end <= (now or timezone.now())
    return {
        "id": str(lesson.pk),
        "title": lesson.attendee_name + (" · trial" if lesson.kind == Lesson.Kind.TRIAL else ""),
        "start": lesson.start.isoformat(),
        "end": lesson.end.isoformat(),
        "url": reverse("tutor_lesson", args=[lesson.pk]),
        "className": f"lesson-event kind-{lesson.kind}" + (" is-past" if over else ""),
        "extendedProps": {"kind": lesson.kind},
        **({"editable": False} if over else {}),
    }


def hold_event(lesson: Lesson) -> dict:
    """A trial time held while someone confirms their email: taken for now, not yet booked."""
    return {
        "id": f"hold-{lesson.pk}", "title": f"{lesson.attendee_name} · confirming", "editable": False,
        "start": lesson.start.isoformat(), "end": lesson.end.isoformat(),
        "url": reverse("tutor_lesson", args=[lesson.pk]), "className": "hold-event",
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
        return self.lessons() + self.holds() + self.open_hours() + self.time_off()

    def lessons(self) -> list[dict]:
        lessons = Lesson.objects.scheduled().overlapping(self.start, self.end).select_related("student", "prospect")
        now = timezone.now()
        return [lesson_event(lesson, now) for lesson in lessons]

    def holds(self) -> list[dict]:
        held = Lesson.objects.holding(timezone.now()).filter(status=Lesson.Status.PENDING)
        return [hold_event(lesson) for lesson in held.overlapping(self.start, self.end).select_related("prospect")]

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


LESSONS_BEFORE, LESSONS_AFTER = timedelta(days=30), timedelta(days=120)  # lessons that widen the grid


def visible_hours(default=("07:00", "21:00")) -> tuple[str, str]:
    """The tutor's calendar shows from an hour before the earliest open hour or lesson to an
    hour after the latest, so a lesson outside open hours is never off the grid."""
    spans = _open_hour_spans() + _lesson_spans(timezone.now())
    if not spans:
        return default
    first, last = min(s for s, _ in spans), max(e for _, e in spans)
    return f"{max(0, int(first) - 1):02d}:00", f"{min(24, ceil(last) + 1):02d}:00"


def _hours(moment) -> float:
    return moment.hour + moment.minute / 60


def _open_hour_spans() -> list[tuple[float, float]]:
    return [(_hours(b.start_time), _hours(b.end_time)) for b in WeeklyAvailability.objects.all()]


def _lesson_spans(now: datetime) -> list[tuple[float, float]]:
    """Booked lessons near now, as hours on the tutor's clock (one past midnight runs to 24)."""
    near = Lesson.objects.scheduled().filter(start__gte=now - LESSONS_BEFORE, start__lte=now + LESSONS_AFTER)
    local = [(timezone.localtime(s), timezone.localtime(e)) for s, e in near.values_list("start", "end")]
    return [(_hours(s), 24 if e.date() > s.date() else _hours(e)) for s, e in local]
