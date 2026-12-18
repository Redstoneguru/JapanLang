"""The tutor's Day and Week grid covers every booked lesson, not just open hours (F5).
Clock: Monday 1 March 2027, 09:00 in Los Angeles (the tutor's zone)."""

from datetime import datetime, time, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from scheduling.calendar_events import visible_hours
from scheduling.models import Lesson, WeeklyAvailability

User = get_user_model()
pytestmark = pytest.mark.django_db
LA = ZoneInfo("America/Los_Angeles")
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=LA)


@pytest.fixture(autouse=True)
def fixed_clock():
    with patch("django.utils.timezone.now", return_value=NOW), timezone.override(LA):
        yield


@pytest.fixture
def hours():
    WeeklyAvailability.objects.create(weekday=0, start_time=time(16), end_time=time(20))


def lesson(start, minutes=60, **extra):
    aiko, _ = User.objects.get_or_create(username="aiko", defaults={"role": User.Role.STUDENT})
    return Lesson.objects.create(student=aiko, start=start, end=start + timedelta(minutes=minutes), **extra)


def test_open_hours_alone_set_the_grid(hours):
    assert visible_hours() == ("15:00", "21:00")


def test_an_early_lesson_outside_open_hours_widens_it(hours):
    lesson(datetime(2027, 3, 3, 6, tzinfo=LA))
    assert visible_hours() == ("05:00", "21:00")


def test_a_late_lesson_widens_it(hours):
    lesson(datetime(2027, 3, 3, 21, 30, tzinfo=LA))
    assert visible_hours() == ("15:00", "24:00")


def test_a_lesson_past_midnight_runs_to_the_end_of_the_day(hours):
    lesson(datetime(2027, 3, 3, 23, 30, tzinfo=LA))
    assert visible_hours()[1] == "24:00"


def test_cancelled_and_long_past_lessons_do_not_count(hours):
    lesson(datetime(2027, 3, 3, 6, tzinfo=LA), status=Lesson.Status.CANCELLED)
    lesson(datetime(2026, 12, 1, 6, tzinfo=LA))
    assert visible_hours() == ("15:00", "21:00")


def test_lessons_without_open_hours_still_set_it():
    lesson(datetime(2027, 3, 3, 10, tzinfo=LA))
    assert visible_hours() == ("09:00", "12:00")


def test_nothing_at_all_gives_the_default():
    assert visible_hours() == ("07:00", "21:00")
