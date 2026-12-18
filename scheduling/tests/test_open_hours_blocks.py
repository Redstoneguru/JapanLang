"""Open-hours blocks that overlap or touch are one block: no time offered twice, and a lesson
can run across the join (F8). Clock: Monday 1 March 2027, 09:00 in Los Angeles."""

from datetime import datetime, time
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest

from scheduling.availability import SlotFinder, merge_intervals
from scheduling.models import BookingSettings, WeeklyAvailability

pytestmark = pytest.mark.django_db
LA = ZoneInfo("America/Los_Angeles")
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=LA)


@pytest.fixture(autouse=True)
def fixed_clock(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    BookingSettings.objects.update_or_create(pk=1, defaults={"time_zone": "America/Los_Angeles"})
    with patch("django.utils.timezone.now", return_value=NOW):
        yield


def block(start, end, weekday=1):
    WeeklyAvailability.objects.create(weekday=weekday, start_time=time(*start), end_time=time(*end))


def tuesday_times(minutes=60):
    starts = SlotFinder().slots(minutes)
    return [s.astimezone(LA).strftime("%H:%M") for s in starts if s.astimezone(LA).day == 2]


def at(hour, minute=0):
    return datetime(2027, 3, 2, hour, minute, tzinfo=LA)


def test_overlapping_blocks_offer_each_time_once():
    block((9,), (17,))
    block((9,), (12,))
    assert tuesday_times() == ["09:00", "10:00", "11:00", "12:00", "13:00", "14:00", "15:00", "16:00"]


def test_a_lesson_can_run_across_touching_blocks():
    block((9,), (11, 30))
    block((11, 30), (13,))
    assert "11:00" in tuesday_times()


def test_blocks_with_a_gap_stay_apart():
    block((9,), (11, 30))
    block((12,), (14,))
    assert tuesday_times() == ["09:00", "10:00", "12:00", "13:00"]


def test_merging_keeps_order_and_the_widest_end():
    assert merge_intervals([(at(12), at(13)), (at(9), at(17)), (at(18), at(19))]) == [(at(9), at(17)), (at(18), at(19))]
