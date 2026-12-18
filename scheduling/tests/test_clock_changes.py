"""Night-time open hours on the nights the clocks change (F13): every real hour is offered
once. Los Angeles springs forward on 14 March 2027 and falls back on 7 November 2027."""

from datetime import UTC, datetime, time
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest

from scheduling.availability import SlotFinder
from scheduling.models import BookingSettings, WeeklyAvailability

pytestmark = pytest.mark.django_db
LA = ZoneInfo("America/Los_Angeles")


@pytest.fixture(autouse=True)
def night_hours(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    BookingSettings.objects.update_or_create(pk=1, defaults={"time_zone": "America/Los_Angeles"})
    WeeklyAvailability.objects.create(weekday=6, start_time=time(0), end_time=time(4))  # Sundays 00:00–04:00


def sunday_slots(now, day):
    with patch("django.utils.timezone.now", return_value=now):
        starts = SlotFinder().slots(60)
    return [s for s in starts if s.astimezone(LA).date() == day]


def test_spring_forward_offers_each_real_hour_once():
    starts = sunday_slots(datetime(2027, 3, 10, 9, tzinfo=LA), datetime(2027, 3, 14).date())
    assert len(set(s.astimezone(UTC) for s in starts)) == len(starts) == 3  # 00:00, 01:00, 03:00
    assert [s.astimezone(LA).hour for s in starts] == [0, 1, 3]


def test_fall_back_offers_the_repeated_hour_too():
    starts = sunday_slots(datetime(2027, 11, 3, 9, tzinfo=LA), datetime(2027, 11, 7).date())
    assert len(set(s.astimezone(UTC) for s in starts)) == len(starts) == 5  # 00, 01 PDT, 01 PST, 02, 03


def test_an_ordinary_night_is_unchanged():
    starts = sunday_slots(datetime(2027, 3, 17, 9, tzinfo=LA), datetime(2027, 3, 21).date())
    assert [s.astimezone(LA).hour for s in starts] == [0, 1, 2, 3]
