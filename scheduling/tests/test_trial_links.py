"""A learner's trial stays theirs (accounts/identity.py): booked from the account, confirmed
in another browser, under another spelling of their address, or after changing their email.

The clock is fixed at Monday 1 March 2027, 09:00 in Los Angeles; open hours are
Monday–Friday 16:00–20:00.
"""

from datetime import datetime, time
from unittest.mock import patch
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import pytest
from django.test import Client
from django.utils import timezone

from accounts.models import User
from leads.learner_trial import LearnerTrial
from leads.trial_stage import BOOKED, trial_stage
from scheduling.booking import BookingService
from scheduling.models import Lesson, Prospect, WeeklyAvailability
from scheduling.trials import confirm_url

pytestmark = pytest.mark.django_db
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=ZoneInfo("America/Los_Angeles"))
TRIAL = {"start": "2027-03-02T16:00:00-08:00", "name": "Mia", "email": "mia@gmail.com",
         "time_zone": "America/Los_Angeles", "website": ""}


@pytest.fixture(autouse=True)
def fixed_clock(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    for weekday in range(5):
        WeeklyAvailability.objects.create(weekday=weekday, start_time=time(16), end_time=time(20))
    with patch("django.utils.timezone.now", return_value=NOW):
        yield


def learner(email="mia@gmail.com", confirmed=False) -> User:
    user = User.objects.create_user("mia", email=email, password="pw", role=User.Role.LEARNER)
    if confirmed:
        User.objects.filter(pk=user.pk).update(email_confirmed_at=timezone.now())
        user.refresh_from_db()
    return user


def book(client, **changes) -> Lesson:
    client.post("/book/", TRIAL | changes)
    return Lesson.objects.latest("created_at")


def confirm_elsewhere(lesson: Lesson) -> None:
    """Clicks the emailed link in another browser (a phone's mail app), not logged in."""
    Client().post(urlsplit(confirm_url(lesson)).path)


# ---------- booked from the account ----------
def test_a_learners_own_booking_is_linked_to_the_account(client):
    user = learner()
    client.force_login(user)
    assert book(client).prospect.account == user


def test_a_booking_for_another_address_is_not_theirs(client):
    client.force_login(learner())
    assert book(client, email="friend@example.com").prospect.account is None


def test_an_unconfirmed_learner_sees_a_trial_they_confirmed_in_another_browser(client):
    user = learner()
    client.force_login(user)
    lesson = book(client)
    confirm_elsewhere(lesson)
    lesson.refresh_from_db()
    assert lesson.is_scheduled
    assert LearnerTrial(user).upcoming == lesson
    assert "Your free trial:" in client.get("/").content.decode()


def test_confirming_elsewhere_still_doesnt_confirm_the_account(client):
    user = learner()
    client.force_login(user)
    confirm_elsewhere(book(client))
    user.refresh_from_db()
    assert not user.email_confirmed


# ---------- another spelling ----------
def test_a_trial_under_another_spelling_joins_the_confirmed_account():
    user = learner("mia@gmail.com", confirmed=True)
    lesson = book(Client(), email="M.ia+japanese@googlemail.com")
    confirm_elsewhere(lesson)
    assert Prospect.objects.get(pk=lesson.prospect_id).account == user
    assert LearnerTrial(user).upcoming == lesson


def test_nudges_and_the_booking_rule_agree_on_another_spelling():
    """The nudges stop for a trial the booking form would count, so the app never says both
    "book a free trial" and "you already have one"."""
    user = learner("mia@gmail.com")
    book(Client(), email="m.i.a@gmail.com")
    assert trial_stage(user.email, timezone.now(), user) == BOOKED


# ---------- changing the account's email ----------
def change_email(client, email):
    client.post("/settings/", {"email": email, "current_password": "pw", "new_cards_per_day": 10})


def test_a_confirmed_learner_keeps_their_trial_after_changing_email(client):
    user = learner(confirmed=True)
    lesson = book(Client(), email="mia@gmail.com")
    confirm_elsewhere(lesson)
    client.force_login(user)
    change_email(client, "mia@example.com")
    user.refresh_from_db()
    assert user.email == "mia@example.com" and not user.email_confirmed
    assert LearnerTrial(user).upcoming == lesson


def test_changing_email_doesnt_get_a_second_free_trial(client):
    user = learner(confirmed=True)
    client.force_login(user)
    book(client)
    change_email(client, "mia@example.com")
    client.post("/book/", TRIAL | {"email": "mia@example.com", "start": "2027-03-03T16:00:00-08:00"})
    assert Lesson.objects.count() == 1


# ---------- fixing a typo in a pending booking ----------
def test_moving_a_booking_to_someone_elses_address_unlinks_it(client):
    client.force_login(learner())
    lesson = book(client)
    BookingService().change_trial_email(lesson, "friend@example.com")
    assert Prospect.objects.get(pk=lesson.prospect_id).account is None


def test_a_new_spelling_of_the_same_inbox_stays_linked(client):
    """(The booking form itself refuses a respelling as "already booked"; this is the rule underneath.)"""
    user = learner()
    client.force_login(user)
    lesson = book(client)
    BookingService()._rehold(lesson, "m.i.a@gmail.com")
    assert Prospect.objects.get(pk=lesson.prospect_id).account == user
