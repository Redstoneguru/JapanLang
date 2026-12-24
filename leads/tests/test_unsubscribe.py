"""Unsubscribing: the signed link, the page (open asks, the button does it), the one-click
POST from email apps, and Postmark's own unsubscribe reports."""

from types import SimpleNamespace

import pytest
from anymail.signals import EventType
from django.test import Client

from leads.models import FollowUp, Lead
from leads.receivers import unsubscribe_on_report
from leads.unsubscribe import email_for_code, is_subscribed, unsubscribe, unsubscribe_url

from .conftest import make_lead

pytestmark = pytest.mark.django_db


def path_of(url: str) -> str:
    return "/" + url.split("://", 1)[1].split("/", 1)[1]


def test_the_link_carries_the_inbox_and_cannot_be_forged():
    code = unsubscribe_url("Kai.Lee+x@gmail.com").rstrip("/").rsplit("/", 1)[1]
    assert email_for_code(code) == "kailee@gmail.com"
    assert email_for_code(code[:-2] + "xx") is None


def test_unsubscribing_clears_every_guide_and_spelling():
    make_lead("kai.lee@gmail.com")
    make_lead("kailee@gmail.com", guide="learn-hiragana", consent=False, consent_pending=True)
    unsubscribe("kailee+news@gmail.com")
    assert not Lead.objects.filter(marketing_consent=True).exists()
    assert not Lead.objects.filter(consent_pending=True).exists()
    assert FollowUp.objects.get(email_key="kailee@gmail.com").ending == FollowUp.Ending.UNSUBSCRIBED


def test_unsubscribing_twice_keeps_the_first_ending():
    make_lead()
    unsubscribe("kai@example.com")
    first = FollowUp.objects.get().ended_at
    unsubscribe("kai@example.com")
    assert FollowUp.objects.get().ended_at == first


def test_opening_the_link_only_asks(client):
    make_lead()
    page = client.get(path_of(unsubscribe_url("kai@example.com"))).content.decode()
    assert "Unsubscribe?" in page and is_subscribed("kai@example.com")


def test_the_button_unsubscribes(client):
    make_lead()
    page = client.post(path_of(unsubscribe_url("kai@example.com"))).content.decode()
    assert "You're unsubscribed" in page and not is_subscribed("kai@example.com")


def test_one_click_post_works_without_a_csrf_token():
    make_lead()
    response = Client(enforce_csrf_checks=True).post(path_of(unsubscribe_url("kai@example.com")),
                                                     {"List-Unsubscribe": "One-Click"})
    assert response.status_code == 200 and not is_subscribed("kai@example.com")


def test_a_forged_link_is_not_found(client):
    assert client.get("/free/unsubscribe/not-a-real-code/").status_code == 404


@pytest.mark.parametrize("kind", [EventType.UNSUBSCRIBED, EventType.COMPLAINED])
def test_postmarks_reports_unsubscribe(kind):
    make_lead()
    unsubscribe_on_report(None, SimpleNamespace(event_type=kind, recipient="kai@example.com"), "Postmark")
    assert not is_subscribed("kai@example.com")


def test_other_reports_change_nothing():
    make_lead()
    unsubscribe_on_report(None, SimpleNamespace(event_type=EventType.DELIVERED, recipient="kai@example.com"), "Postmark")
    assert is_subscribed("kai@example.com")
