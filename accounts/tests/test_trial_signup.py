"""Signing up after booking a free trial: the form is filled in from the trial, and an
address this browser proved (by clicking the trial's confirmation link) starts confirmed.

The clock is fixed at Monday 1 March 2027, 09:00 in Los Angeles; open hours are
Monday–Friday 16:00–20:00.
"""

from datetime import datetime, time
from unittest.mock import patch
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import pytest
from django.core.cache import cache
from django.test import Client
from django.urls import reverse

from accounts.models import User
from leads.models import Lead
from scheduling.models import WeeklyAvailability

pytestmark = pytest.mark.django_db
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=ZoneInfo("America/Los_Angeles"))
TRIAL = {"start": "2027-03-02T16:00:00-08:00", "name": "Mia Tanaka", "email": "Mia@Example.com",
         "time_zone": "America/Los_Angeles", "website": ""}
SIGNUP = {"first_name": "Mia", "email": "mia@example.com", "password": "Kana-2027!", "website": ""}


@pytest.fixture(autouse=True)
def fixed_clock(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    cache.clear()
    for weekday in range(5):
        WeeklyAvailability.objects.create(weekday=weekday, start_time=time(16), end_time=time(20))
    with patch("django.utils.timezone.now", return_value=NOW):
        yield


def book(client):
    """Books, landing on the trial's page as a browser does (that's what remembers the trial)."""
    client.post("/book/", TRIAL, follow=True)


def confirm(client, mailoutbox):
    """Opens the confirmation link from the email and lets the page confirm."""
    link = next(l for l in mailoutbox[0].body.splitlines() if "/book/confirm/" in l)
    client.post(urlsplit(link.strip()).path)


def sign_up(client, **changes):
    return client.post(reverse("signup"), SIGNUP | changes)


def new_account() -> User:
    return User.objects.get(email="mia@example.com")


def welcome(mailoutbox):
    return next(m for m in mailoutbox if m.subject.startswith("Welcome"))


# ---------- the form is filled in ----------
def test_the_sign_up_form_is_filled_in_from_the_trial(client, mailoutbox):
    book(client)
    form = client.get(reverse("signup")).context["form"]
    assert form.initial == {"first_name": "Mia", "email": "mia@example.com"}


def test_the_known_details_are_shown_as_one_line(client, mailoutbox):
    book(client)
    page = client.get(reverse("signup")).content.decode()
    assert 'class="known-identity"' in page and "Saving to <b>mia@example.com</b>" in page
    assert "Not you?" in page


def test_without_a_trial_the_form_is_empty_and_open(client):
    response = client.get(reverse("signup"))
    assert response.context["form"].initial == {} and "known-identity" not in response.content.decode()


def test_a_tutors_sign_up_link_wins_over_the_trial(client, mailoutbox):
    book(client)
    form = client.get(reverse("signup") + "?first_name=Ken&email=ken@example.com").context["form"]
    assert form.initial == {"first_name": "Ken", "email": "ken@example.com"}


def test_a_mistake_in_the_known_details_opens_them(client, mailoutbox):
    book(client)
    page = sign_up(client, email="not-an-email").content.decode()
    assert '<details class="known-identity" open>' in page


# ---------- a proved address starts confirmed ----------
def test_confirming_the_trial_then_signing_up_starts_confirmed(client, mailoutbox):
    book(client)
    confirm(client, mailoutbox)
    sign_up(client, marketing_consent="on")
    user = new_account()
    assert user.email_confirmed
    lead = Lead.objects.get(guide=Lead.APP_SIGNUP)
    assert lead.is_confirmed and lead.marketing_consent


def test_a_confirmed_account_gets_no_confirm_link_or_banner(client, mailoutbox):
    book(client)
    confirm(client, mailoutbox)
    sign_up(client)
    email = welcome(mailoutbox)
    assert "/free/confirm/" not in email.body and "please confirm" not in email.body.lower()
    assert "Please confirm your email address" not in client.get(reverse("home")).content.decode()


def test_the_browser_that_only_booked_still_has_to_confirm(client, mailoutbox):
    """Someone could book with another person's address; only the inbox's click proves it."""
    book(client)
    confirm(Client(), mailoutbox)  # the inbox owner, in another browser
    sign_up(client)
    assert not new_account().email_confirmed
    assert "/free/confirm/" in welcome(mailoutbox).body


def test_signing_up_with_another_address_still_has_to_confirm(client, mailoutbox):
    book(client)
    confirm(client, mailoutbox)
    client.post(reverse("signup"), SIGNUP | {"email": "other@example.com"})
    assert not User.objects.get(email="other@example.com").email_confirmed

