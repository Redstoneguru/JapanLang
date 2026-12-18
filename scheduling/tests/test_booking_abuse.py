"""Booking can't be used to block trials, dodge the one-trial rule, or crash the free-times API."""

from datetime import datetime, time, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.test import Client

from scheduling.booking import BookingError, BookingService
from scheduling.models import BookingSettings, WeeklyAvailability
from scheduling.trials import HAS_TRIAL_BOOKED, HOLD, refusal_for

pytestmark = pytest.mark.django_db
LA = ZoneInfo("America/Los_Angeles")
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=LA)


def at(day, hour):
    return datetime(2027, 3, day, hour, tzinfo=LA)


@pytest.fixture(autouse=True)
def setup(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    for weekday in range(5):
        WeeklyAvailability.objects.create(weekday=weekday, start_time=time(16), end_time=time(20))
    with patch("django.utils.timezone.now", return_value=NOW):
        yield


def book(start, email):
    return BookingService(now=NOW).book_trial(start, {"name": "X", "email": email, "time_zone": "UTC"})


def one_trial_a_week():
    config = BookingSettings.load()
    config.max_trials_per_week = 1
    config.save()


def test_a_hold_fills_the_weekly_cap_while_it_lasts():
    """So nobody else is let through to confirm a week that's already taken (F25)."""
    one_trial_a_week()
    book(at(2, 16), "first@example.com")
    with pytest.raises(BookingError):
        book(at(3, 16), "second@example.com")


def test_a_hold_that_ran_out_frees_the_week():
    one_trial_a_week()
    book(at(2, 16), "first@example.com")
    assert BookingService(now=NOW + HOLD + timedelta(minutes=1)).book_trial(
        at(3, 16), {"name": "B", "email": "second@example.com", "time_zone": ""})


def test_confirming_a_hold_in_a_capped_week_succeeds():
    one_trial_a_week()
    assert BookingService(now=NOW).confirm_trial(book(at(2, 16), "a@example.com")).is_scheduled


def test_email_variants_count_as_one_person():
    BookingService(now=NOW).confirm_trial(book(at(2, 16), "mia@gmail.com"))
    again = book(at(3, 16), "m.i.a+again@gmail.com")  # held, but its email explains why not (F30)
    assert refusal_for(again, NOW) == HAS_TRIAL_BOOKED
    with pytest.raises(BookingError):
        BookingService(now=NOW).confirm_trial(again)


@pytest.mark.parametrize("query", ["?token=nonsense", "?lesson=abc", "?kind=lesson&trial=nonsense"])
def test_malformed_values_dont_crash_the_free_times_api(query, django_user_model):
    client = Client()
    client.force_login(django_user_model.objects.create_user("kai", password="pw", role="student"))
    assert client.get("/api/schedule/slots/" + query).status_code == 200
