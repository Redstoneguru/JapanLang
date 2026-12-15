"""Booking can't be used to block trials, dodge the one-trial rule, or crash the free-times API."""

from datetime import datetime, time
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.test import Client

from scheduling.booking import BookingError, BookingService
from scheduling.models import BookingSettings, WeeklyAvailability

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


def test_unconfirmed_holds_dont_fill_the_weekly_cap():
    config = BookingSettings.load()
    config.max_trials_per_week = 1
    config.save()
    book(at(2, 16), "fake1@example.com")
    assert book(at(3, 16), "real@example.com")  # a fake hold doesn't use up the week


def test_confirming_rechecks_the_weekly_cap():
    config = BookingSettings.load()
    config.max_trials_per_week = 1
    config.save()
    first, second = book(at(2, 16), "a@example.com"), book(at(3, 16), "b@example.com")
    BookingService(now=NOW).confirm_trial(first)
    with pytest.raises(BookingError):
        BookingService(now=NOW).confirm_trial(second)


def test_email_variants_count_as_one_person():
    BookingService(now=NOW).confirm_trial(book(at(2, 16), "mia@gmail.com"))
    with pytest.raises(BookingError):
        book(at(3, 16), "m.i.a+again@gmail.com")


@pytest.mark.parametrize("query", ["?token=nonsense", "?lesson=abc", "?kind=lesson&trial=nonsense"])
def test_malformed_values_dont_crash_the_free_times_api(query, django_user_model):
    client = Client()
    client.force_login(django_user_model.objects.create_user("kai", password="pw", role="student"))
    assert client.get("/api/schedule/slots/" + query).status_code == 200
