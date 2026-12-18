"""iCalendar (.ics) output: the tutor's subscribable feed and per-lesson email attachments.

Every file about a lesson uses the same UID, so a calendar app treats a later file as a new
version of the same event: SEQUENCE grows with every file sent (seconds since 2026), so the
newest time wins, and a cancellation is METHOD:CANCEL with STATUS:CANCELLED, which removes it.
Times are written in UTC, so no time zone definition (VTIMEZONE) is needed.
"""

from datetime import UTC, datetime, timedelta
from email.utils import parseaddr

from django.conf import settings
from django.utils import timezone
from icalendar import Calendar, Event

from .models import Lesson

FEED_PAST_DAYS = 60
FEED_FUTURE_DAYS = 180
SEQUENCE_FROM = datetime(2026, 1, 1, tzinfo=UTC)


def _calendar(name: str) -> Calendar:
    cal = Calendar()
    cal.add("prodid", "-//JapanLang//Lessons//EN")
    cal.add("version", "2.0")
    cal.add("x-wr-calname", name)
    return cal


def sequence(now: datetime) -> int:
    """A version number that is higher for every later file about the same lesson."""
    return int((now - SEQUENCE_FROM).total_seconds())


def lesson_event(lesson: Lesson, for_tutor: bool) -> Event:
    now = timezone.now()
    event = Event()
    event.add("uid", f"lesson-{lesson.manage_token}@japanlang")
    event.add("dtstart", lesson.start.astimezone(UTC))
    event.add("dtend", lesson.end.astimezone(UTC))
    event.add("dtstamp", now)
    event.add("last-modified", now)
    event.add("sequence", sequence(now))
    event.add("summary", f"{lesson.get_kind_display()}: {lesson.attendee_name}" if for_tutor else _their_title(lesson))
    event.add("description", lesson.meeting_link or "")
    if lesson.meeting_link:
        event.add("location", lesson.meeting_link)
    return event


def _their_title(lesson: Lesson) -> str:
    return "Free trial Japanese lesson" if lesson.kind == Lesson.Kind.TRIAL else "Japanese lesson"


def tutor_feed(now=None) -> bytes:
    now = now or timezone.now()
    lessons = Lesson.objects.scheduled().filter(
        start__gte=now - timedelta(days=FEED_PAST_DAYS), start__lte=now + timedelta(days=FEED_FUTURE_DAYS)
    ).select_related("student", "prospect")
    cal = _calendar("JapanLang lessons")
    for lesson in lessons:
        cal.add_component(lesson_event(lesson, for_tutor=True))
    return cal.to_ical()


def single_lesson(lesson: Lesson, cancelled: bool = False) -> bytes:
    """The attachment for an email about one lesson; `cancelled` makes it remove the event."""
    return _attachment([lesson], cancelled)


def cancelled_lessons(lessons: list[Lesson]) -> bytes:
    """One attachment that removes several cancelled lessons."""
    return _attachment(lessons, cancelled=True)


def _attachment(lessons: list[Lesson], cancelled: bool) -> bytes:
    cal = _calendar("Japanese lesson")
    cal.add("method", "CANCEL" if cancelled else "PUBLISH")
    for lesson in lessons:
        event = lesson_event(lesson, for_tutor=False)
        event.add("organizer", f"mailto:{parseaddr(settings.DEFAULT_FROM_EMAIL)[1]}")
        event.add("status", "CANCELLED" if cancelled else "CONFIRMED")
        cal.add_component(event)
    return cal.to_ical()


def site_url(path: str) -> str:
    return settings.SITE_URL.rstrip("/") + path
