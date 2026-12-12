"""iCalendar (.ics) output: the tutor's subscribable feed and per-lesson email attachments."""

from datetime import timedelta

from django.conf import settings
from django.utils import timezone
from icalendar import Calendar, Event

from .models import Lesson

FEED_PAST_DAYS = 60
FEED_FUTURE_DAYS = 180


def _calendar(name: str) -> Calendar:
    cal = Calendar()
    cal.add("prodid", "-//JapanLang//Lessons//EN")
    cal.add("version", "2.0")
    cal.add("x-wr-calname", name)
    return cal


def lesson_event(lesson: Lesson, for_tutor: bool) -> Event:
    event = Event()
    event.add("uid", f"lesson-{lesson.manage_token}@japanlang")
    event.add("dtstart", lesson.start)
    event.add("dtend", lesson.end)
    event.add("dtstamp", timezone.now())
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


def single_lesson(lesson: Lesson) -> bytes:
    cal = _calendar("Japanese lesson")
    cal.add("method", "PUBLISH")
    cal.add_component(lesson_event(lesson, for_tutor=False))
    return cal.to_ical()


def site_url(path: str) -> str:
    return settings.SITE_URL.rstrip("/") + path
