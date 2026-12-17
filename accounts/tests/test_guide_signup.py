"""Signing up after confirming a free guide: the form is filled in from the guide, and the
address this browser proved (by opening the guide's emailed link) starts confirmed
(accounts/known_visitor.py, leads/remembered_lead.py, accounts/proved_email.py)."""

from urllib.parse import urlsplit

import pytest
from django.core.cache import cache
from django.test import Client
from django.urls import reverse

from accounts.known_visitor import known_details
from accounts.models import User
from leads.confirm import confirm_url
from leads.models import Lead

pytestmark = pytest.mark.django_db
GUIDE = "manga-sound-effects"
SIGNUP = {"first_name": "Mia", "email": "mia@example.com", "password": "Kana-2027!", "website": ""}


@pytest.fixture(autouse=True)
def no_rate_limits():
    cache.clear()


def ask_for_guide(name="Mia", email="Mia@Example.com") -> Lead:
    return Lead.record(email, GUIDE, name, False, {})


def open_link(client, lead: Lead) -> None:
    client.post(urlsplit(confirm_url(lead)).path)


def signup_form(client):
    return client.get(reverse("signup")).context["form"]


def test_the_sign_up_form_is_filled_in_from_the_guide(client):
    open_link(client, ask_for_guide())
    assert signup_form(client).initial == {"first_name": "Mia", "email": "mia@example.com"}


def test_the_known_details_are_shown_as_one_line(client):
    open_link(client, ask_for_guide())
    page = client.get(reverse("signup")).content.decode()
    assert "Saving to <b>mia@example.com</b>" in page


def test_a_browser_that_only_asked_gets_an_empty_form(client):
    ask_for_guide()
    assert signup_form(client).initial == {}


def test_an_address_with_an_account_is_not_filled_in(client):
    open_link(client, ask_for_guide())
    User.objects.create_user("mia", email="mia@example.com", password="pw", role=User.Role.LEARNER)
    assert signup_form(client).initial == {}


def test_signing_up_after_the_guide_starts_confirmed(client):
    open_link(client, ask_for_guide())
    client.post(reverse("signup"), SIGNUP)
    assert User.objects.get(email="mia@example.com").email_confirmed


def test_the_inbox_clicking_elsewhere_proves_nothing_here(client):
    lead = ask_for_guide()
    open_link(Client(), lead)  # the inbox owner, in another browser
    client.post(reverse("signup"), SIGNUP)
    assert not User.objects.get(email="mia@example.com").email_confirmed


def test_known_details_prefer_the_trial(rf, monkeypatch):
    monkeypatch.setattr("accounts.known_visitor._from_trial", lambda request: ("Hana Ito", "hana@example.com"))
    monkeypatch.setattr("accounts.known_visitor._from_guide", lambda request: ("Mia", "mia@example.com"))
    assert known_details(rf.get("/")) == {"first_name": "Hana", "email": "hana@example.com"}


def test_known_details_fall_back_to_the_guide(rf, monkeypatch):
    monkeypatch.setattr("accounts.known_visitor._from_trial", lambda request: None)
    monkeypatch.setattr("accounts.known_visitor._from_guide", lambda request: ("Mia", "Mia@Example.com "))
    assert known_details(rf.get("/")) == {"first_name": "Mia", "email": "mia@example.com"}
