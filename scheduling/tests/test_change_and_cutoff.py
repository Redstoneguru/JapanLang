"""The change picker doesn't offer a booking's own time (F28); a time past the notice cut-off
says so (F29), but a held trial confirmed a few minutes later still counts.
Clock: Monday 1 March 2027, 09:00 in Los Angeles."""

from datetime import datetime, time, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from scheduling.booking import BookingError, BookingService
from scheduling.models import BookingSettings, Lesson, WeeklyAvailability
from scheduling.trials import HOLD

User = get_user_model()
pytestmark = pytest.mark.django_db
LA = ZoneInfo("America/Los_Angeles")
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=LA)


@pytest.fixture(autouse=True)
def fixed_clock(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    BookingSettings.objects.update_or_create(pk=1, defaults={"time_zone": "America/Los_Angeles"})
    for weekday in range(7):
        WeeklyAvailability.objects.create(weekday=weekday, start_time=time(8), end_time=time(20))
    with patch("django.utils.timezone.now", return_value=NOW):
        yield


def details(email="mia@example.com"):
    return {"name": "Mia", "email": email, "time_zone": ""}


# ---------- F28 ----------
def test_the_change_picker_leaves_out_the_current_time():
    trial = BookingService(NOW).book_trial(datetime(2027, 3, 3, 11, tzinfo=LA), details())
    url = f"/api/schedule/slots/?kind=trial&token={trial.manage_token}"
    starts = [datetime.fromisoformat(s) for s in Client().get(url).json()["slots"]]
    assert trial.start not in starts and datetime(2027, 3, 3, 12, tzinfo=LA) in starts


# ---------- F29 ----------
def test_a_time_inside_the_notice_period_says_so():
    with pytest.raises(BookingError, match="less than 24 hours away"):
        BookingService(NOW).book_trial(NOW + timedelta(hours=23), details())


def test_a_held_trial_confirmed_after_the_cut_off_passes_still_counts():
    start = NOW + timedelta(hours=24)  # bookable right now, at the very edge
    trial = BookingService(NOW).book_trial(start, details())
    later = NOW + timedelta(minutes=10)
    assert BookingService(later).confirm_trial(trial).status == Lesson.Status.SCHEDULED


def test_a_trial_whose_hold_ran_out_is_judged_afresh():
    trial = BookingService(NOW).book_trial(NOW + timedelta(hours=24), details())
    with pytest.raises(BookingError, match="less than 24 hours away"):
        BookingService(NOW + HOLD + timedelta(minutes=1)).confirm_trial(trial)
