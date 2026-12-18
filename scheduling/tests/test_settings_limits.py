"""The settings form refuses values that would break booking or hang the server (F2, F3)."""

from datetime import datetime, time
from zoneinfo import ZoneInfo

import pytest

from scheduling.forms import BookingSettingsForm
from scheduling.models import BookingSettings
from scheduling.trials import end_of_block_starts

pytestmark = pytest.mark.django_db
LA = ZoneInfo("America/Los_Angeles")
GOOD = {"time_zone": "America/Los_Angeles", "lesson_minutes": 60, "trial_minutes": 15, "notice_hours": 24,
        "days_ahead": 28, "buffer_minutes": 0, "max_trials_per_week": 0, "trial_times": "any"}


def form(**changes):
    return BookingSettingsForm({**GOOD, **changes}, instance=BookingSettings.load())


def test_sensible_settings_are_accepted():
    assert form().is_valid()


@pytest.mark.parametrize("field, value", [
    ("lesson_minutes", 0), ("lesson_minutes", 481), ("trial_minutes", 0), ("trial_minutes", 241),
    ("days_ahead", 0), ("days_ahead", 181), ("notice_hours", 721), ("buffer_minutes", 241),
])
def test_values_that_break_booking_are_refused(field, value):
    assert field in form(**{field: value}).errors


def test_packed_trials_of_no_length_give_no_times_instead_of_hanging():
    window = (datetime(2027, 3, 1, 16, tzinfo=LA), datetime(2027, 3, 1, 20, tzinfo=LA))
    assert list(end_of_block_starts(window, 0)) == []
