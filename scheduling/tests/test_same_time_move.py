"""Moving a lesson or trial to the time it already has changes nothing: the person is told so,
and no "has moved" email goes out.

The clock is fixed at Monday 1 March 2027, 09:00 in Los Angeles; open hours are
Monday–Friday 16:00–20:00.
"""

from datetime import datetime, time, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from scheduling.booking import SAME_TIME, BookingError, BookingService
from scheduling.models import Lesson, Prospect, WeeklyAvailability

pytestmark = pytest.mark.django_db
LA = ZoneInfo("America/Los_Angeles")
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=LA)
START = datetime(2027, 3, 3, 17, 0, tzinfo=LA)


@pytest.fixture(autouse=True)
def fixed_clock(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    for weekday in range(5):
        WeeklyAvailability.objects.create(weekday=weekday, start_time=time(16), end_time=time(20))
    with patch("django.utils.timezone.now", return_value=NOW):
        yield


@pytest.fixture
def trial(db) -> Lesson:
    prospect = Prospect.objects.create(name="Mia", email="mia@example.com")
    return Lesson.objects.create(start=START, end=START + timedelta(minutes=15), kind=Lesson.Kind.TRIAL,
                                 status=Lesson.Status.SCHEDULED, prospect=prospect)


def move_to(start) -> dict:
    return {"start": start.isoformat(), "time_zone": "America/Los_Angeles"}


def test_the_service_refuses_the_same_time(trial):
    with pytest.raises(BookingError, match="already when it is"):
        BookingService().reschedule(trial, START)


def test_the_service_still_moves_to_a_new_time(trial):
    BookingService().reschedule(trial, START + timedelta(hours=1))
    assert trial.start == START + timedelta(hours=1)


def test_a_prospect_picking_their_own_time_gets_no_email(client, trial, mailoutbox):
    response = client.post(f"/book/{trial.manage_token}/change/", move_to(START))
    assert SAME_TIME.replace("'", "&#x27;") in response.content.decode() and mailoutbox == []


def test_a_student_picking_their_own_time_gets_no_email(mailoutbox):
    kai = get_user_model().objects.create_user("kai", email="kai@example.com", password="pw", role="student")
    lesson = Lesson.objects.create(start=START, end=START + timedelta(hours=1), student=kai)
    c = Client()
    c.force_login(kai)
    response = c.post(f"/lessons/{lesson.pk}/change/", move_to(START))
    assert "already when it is" in response.content.decode() and mailoutbox == []
