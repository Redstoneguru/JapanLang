"""A logged-in learner whose email is already confirmed is booked straight away; anyone
else gets an email to confirm the trial first.

The clock is fixed at Monday 1 March 2027, 09:00 in Los Angeles; open hours are
Monday–Friday 16:00–20:00.
"""

from datetime import datetime, time
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.core.cache import cache
from django.utils import timezone

from accounts.models import User
from scheduling.models import BookingSettings, Lesson, WeeklyAvailability

pytestmark = pytest.mark.django_db
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=ZoneInfo("America/Los_Angeles"))
TRIAL = {"start": "2027-03-02T16:00:00-08:00", "name": "Mia", "email": "mia@example.com",
         "time_zone": "America/Los_Angeles", "website": ""}


@pytest.fixture(autouse=True)
def fixed_clock(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    cache.clear()
    for weekday in range(5):
        WeeklyAvailability.objects.create(weekday=weekday, start_time=time(16), end_time=time(20))
    with patch("django.utils.timezone.now", return_value=NOW):
        yield


def learner(confirmed: bool) -> User:
    user = User.objects.create_user("mia", email="mia@example.com", password="pw", role=User.Role.LEARNER)
    if confirmed:
        User.objects.filter(pk=user.pk).update(email_confirmed_at=timezone.now())
        user.refresh_from_db()
    return user


def subjects(mailoutbox):
    return [m.subject for m in mailoutbox]


def test_a_confirmed_learner_is_booked_without_a_confirmation_email(client, mailoutbox):
    client.force_login(learner(confirmed=True))
    response = client.post("/book/", TRIAL)
    assert response.status_code == 302 and response["Location"].endswith("?confirmed=1")
    assert Lesson.objects.get().is_scheduled
    assert "Please confirm your free trial lesson" not in subjects(mailoutbox)


def test_an_unconfirmed_learner_still_confirms_by_email(client, mailoutbox):
    client.force_login(learner(confirmed=False))
    client.post("/book/", TRIAL)
    assert Lesson.objects.get().is_pending
    assert subjects(mailoutbox) == ["Please confirm your free trial lesson"]


def test_a_confirmed_learner_booking_for_another_address_confirms_by_email(client, mailoutbox):
    client.force_login(learner(confirmed=True))
    client.post("/book/", TRIAL | {"email": "someone.else@example.com"})
    assert Lesson.objects.get().is_pending


def test_one_hour_of_notice_is_written_in_the_singular(client):
    config = BookingSettings.load()
    config.notice_hours = 1
    config.save()
    page = client.get("/book/").content.decode()
    assert "up to 1 hour before" in page and "1 hours" not in page


# ---------- a learner who already has a trial ----------
def test_a_learner_with_a_trial_goes_to_it_not_the_picker(client, mailoutbox):
    client.force_login(learner(confirmed=True))
    client.post("/book/", TRIAL)
    lesson = Lesson.objects.get()
    response = client.get("/book/", follow=True)
    assert response.redirect_chain[0][0] == f"/book/{lesson.manage_token}/"
    assert "You already have a free trial booked. You can change or cancel it here." in response.content.decode()


def test_a_second_booking_by_the_learner_goes_to_their_trial(client, mailoutbox):
    client.force_login(learner(confirmed=True))
    client.post("/book/", TRIAL)
    response = client.post("/book/", TRIAL | {"start": "2027-03-03T16:00:00-08:00"})
    assert response.status_code == 302 and Lesson.objects.count() == 1


def test_a_learner_without_a_trial_gets_the_picker(client):
    client.force_login(learner(confirmed=True))
    response = client.get("/book/")
    assert response.status_code == 200 and "Book my free trial" in response.content.decode()


def test_a_visitor_still_gets_the_picker(client, mailoutbox):
    client.post("/book/", TRIAL)  # an anonymous booking, waiting for its confirmation click
    assert client.get("/book/").status_code == 200
