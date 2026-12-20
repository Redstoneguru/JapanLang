"""A student who booked their free trial before becoming a student: their lessons page and home
call it a free trial, and changing it offers 15-minute trial times, not 60-minute lessons.

The clock is fixed at Monday 1 March 2027, 09:00 in Los Angeles; open hours are
Monday–Friday 16:00–20:00.
"""

from datetime import datetime, time, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from scheduling.models import Lesson, WeeklyAvailability

pytestmark = pytest.mark.django_db
LA = ZoneInfo("America/Los_Angeles")
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=LA)


@pytest.fixture(autouse=True)
def fixed_clock(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    for weekday in range(5):
        WeeklyAvailability.objects.create(weekday=weekday, start_time=time(16), end_time=time(20))
    with patch("django.utils.timezone.now", return_value=NOW):
        yield


@pytest.fixture
def aiko(db):
    return get_user_model().objects.create_user("aiko", email="aiko@example.com", password="pw", role="student")


@pytest.fixture
def trial(aiko) -> Lesson:
    start = datetime(2027, 3, 3, 16, 0, tzinfo=LA)
    return Lesson.objects.create(start=start, end=start + timedelta(minutes=15), kind=Lesson.Kind.TRIAL, student=aiko)


def signed_in(user) -> Client:
    c = Client()
    c.force_login(user)
    return c


def test_changing_a_trial_offers_trial_times(aiko, trial):
    page = signed_in(aiko).get(f"/lessons/{trial.pk}/change/").content.decode()
    assert 'data-minutes="15"' in page and "kind=trial" in page and "15 minutes · your time zone" in page


def test_changing_a_lesson_still_offers_lesson_times(aiko):
    start = datetime(2027, 3, 3, 17, 0, tzinfo=LA)
    lesson = Lesson.objects.create(start=start, end=start + timedelta(hours=1), student=aiko)
    page = signed_in(aiko).get(f"/lessons/{lesson.pk}/change/").content.decode()
    assert 'data-minutes="60"' in page and "kind=lesson" in page


def test_moving_a_trial_keeps_it_a_15_minute_trial(aiko, trial):
    new_start = datetime(2027, 3, 4, 17, 0, tzinfo=LA)
    data = {"start": new_start.isoformat(), "time_zone": "America/Los_Angeles"}
    signed_in(aiko).post(f"/lessons/{trial.pk}/change/", data)
    trial.refresh_from_db()
    assert trial.start == new_start and trial.end - trial.start == timedelta(minutes=15)


def test_lessons_page_and_home_call_it_a_free_trial(aiko, trial):
    c = signed_in(aiko)
    assert "Free trial" in c.get("/lessons/").content.decode()
    assert "Your free trial:" in c.get("/").content.decode()
