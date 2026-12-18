"""Trials someone is still confirming take their time for the tutor too (F15), and the tutor's
calendar shows them, dims past lessons and keeps those in place (F33).
Clock: Monday 1 March 2027, 09:00 in Los Angeles."""

from datetime import date, datetime, time, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model

from scheduling.booking import BookingError, BookingService
from scheduling.calendar_events import TutorCalendarEvents
from scheduling.models import BookingSettings, Lesson, LessonSeries, Prospect
from scheduling.series import SeriesExtender

User = get_user_model()
pytestmark = pytest.mark.django_db
LA = ZoneInfo("America/Los_Angeles")
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=LA)
TUESDAY_5PM = datetime(2027, 3, 2, 17, tzinfo=LA)


@pytest.fixture(autouse=True)
def fixed_clock(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    BookingSettings.objects.update_or_create(pk=1, defaults={"time_zone": "America/Los_Angeles"})
    with patch("django.utils.timezone.now", return_value=NOW):
        yield


@pytest.fixture
def aiko():
    return User.objects.create_user("aiko", email="aiko@example.com", password="pw", role=User.Role.STUDENT)


def held_trial(start=TUESDAY_5PM, hold=timedelta(minutes=20)):
    mia = Prospect.objects.create(name="Mia", email="mia@example.com")
    return Lesson.objects.create(prospect=mia, kind=Lesson.Kind.TRIAL, status=Lesson.Status.PENDING, start=start,
                                 end=start + timedelta(minutes=15), hold_until=NOW + hold)


def tutor_lesson(student, start=TUESDAY_5PM):
    return Lesson(student=student, start=start, end=start + timedelta(hours=1))


def test_the_tutor_cannot_book_over_a_trial_being_confirmed(aiko):
    held_trial()
    with pytest.raises(BookingError, match="waiting for them to confirm"):
        BookingService(NOW).tutor_save(tutor_lesson(aiko))


def test_once_the_hold_runs_out_the_time_is_free(aiko):
    held_trial(hold=-timedelta(minutes=1))
    assert BookingService(NOW).tutor_save(tutor_lesson(aiko)).pk


def test_a_weekly_lesson_skips_a_week_held_for_a_trial(aiko):
    held_trial()
    series = LessonSeries.objects.create(student=aiko, weekday=1, start_time=time(17), starts_on=date(2027, 3, 1))
    SeriesExtender(BookingSettings.load(), NOW).extend(series)
    assert not series.lessons.filter(occurrence=date(2027, 3, 2)).exists()
    assert series.lessons.filter(occurrence=date(2027, 3, 9)).exists()


def events():
    return TutorCalendarEvents(NOW - timedelta(days=2), NOW + timedelta(days=5)).all()


def test_the_calendar_shows_trials_being_confirmed():
    held_trial()
    hold = next(e for e in events() if e.get("className") == "hold-event")
    assert hold["title"] == "Mia · confirming" and hold["editable"] is False


def test_past_lessons_are_dimmed_and_cannot_be_dragged(aiko):
    past = Lesson.objects.create(student=aiko, start=NOW - timedelta(days=1), end=NOW - timedelta(days=1, minutes=-60))
    event = next(e for e in events() if e.get("id") == str(past.pk))
    assert "is-past" in event["className"] and event["editable"] is False


def test_upcoming_lessons_stay_draggable(aiko):
    lesson = Lesson.objects.create(student=aiko, start=TUESDAY_5PM, end=TUESDAY_5PM + timedelta(hours=1))
    event = next(e for e in events() if e.get("id") == str(lesson.pk))
    assert "is-past" not in event["className"] and "editable" not in event
