"""Calendar files sent with lesson emails update and remove the event (F22) and give times in
UTC (F23). Clock: Monday 1 March 2027, 09:00 in Los Angeles."""

from datetime import datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from icalendar import Calendar

from scheduling.emails import LessonMailer
from scheduling.feed import sequence, single_lesson
from scheduling.models import BookingSettings, Lesson

User = get_user_model()
pytestmark = pytest.mark.django_db
LA = ZoneInfo("America/Los_Angeles")
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=LA)


@pytest.fixture(autouse=True)
def fixed_clock(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    settings.DEFAULT_FROM_EMAIL = "JapanLang <lessons@example.com>"
    BookingSettings.objects.update_or_create(pk=1, defaults={"time_zone": "America/Los_Angeles"})
    with patch("django.utils.timezone.now", return_value=NOW):
        yield


@pytest.fixture
def lesson():
    aiko = User.objects.create_user("aiko", email="aiko@example.com", password="pw", role=User.Role.STUDENT)
    start = datetime(2027, 3, 4, 10, tzinfo=LA)  # zone-aware, as the tutor's form saves it
    return Lesson.objects.create(student=aiko, start=start, end=start + timedelta(hours=1))


def parsed(data: bytes):
    cal = Calendar.from_ical(data)
    return cal, next(c for c in cal.walk("VEVENT"))


def attachment(lesson, event):
    msg = LessonMailer(lesson).build_all(event, notify_tutor=False)[0]
    return next((a for a in msg.attachments if a[0] == "lesson.ics"), None)


def test_booking_file_has_sequence_and_status(lesson):
    cal, event = parsed(single_lesson(lesson))
    assert str(cal["method"]) == "PUBLISH" and str(event["status"]) == "CONFIRMED"
    assert int(event["sequence"]) == sequence(NOW) and str(event["organizer"]) == "mailto:lessons@example.com"


def test_a_later_file_has_a_higher_sequence(lesson):
    _, first = parsed(single_lesson(lesson))
    with patch("django.utils.timezone.now", return_value=NOW + timedelta(minutes=5)):
        _, later = parsed(single_lesson(lesson))
    assert int(later["sequence"]) > int(first["sequence"]) and later["uid"] == first["uid"]


def test_a_cancellation_file_removes_the_event(lesson):
    cal, event = parsed(single_lesson(lesson, cancelled=True))
    assert str(cal["method"]) == "CANCEL" and str(event["status"]) == "CANCELLED"


def test_times_are_in_utc_with_no_undefined_zone(lesson):
    data = single_lesson(lesson).decode()
    assert "TZID" not in data and "DTSTART:20270304T180000Z" in data


@pytest.mark.parametrize("event", ["booked", "changed", "updated", "reminder"])
def test_emails_about_a_booked_lesson_attach_an_event(lesson, event):
    assert b"METHOD:PUBLISH" in attachment(lesson, event)[1].encode()


def test_the_cancellation_email_attaches_a_cancellation(lesson):
    assert b"METHOD:CANCEL" in attachment(lesson, "cancelled")[1].encode()
