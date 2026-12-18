"""Limits on emails strangers can make the site send."""

from datetime import datetime, timezone as dt_timezone

import pytest
from django.urls import reverse

from deliverability.guard import PER_ADDRESS_PER_DAY, UnaskedEmailGuard
from deliverability.models import EmailProblem

pytestmark = pytest.mark.django_db


def test_allows_a_new_address():
    assert UnaskedEmailGuard("a@example.com").allows()


def test_never_to_a_bounced_address():
    EmailProblem.objects.create(email="a@example.com", kind="bounced", occurred_at=datetime.now(dt_timezone.utc))
    assert not UnaskedEmailGuard("A@example.com").allows()


def test_per_address_daily_limit():
    for _ in range(PER_ADDRESS_PER_DAY):
        assert UnaskedEmailGuard("a@example.com").allows()
    assert not UnaskedEmailGuard("a@example.com").allows()
    assert UnaskedEmailGuard("b@example.com").allows()


def test_daily_cap_for_all_addresses(settings):
    settings.UNASKED_EMAIL_DAILY_CAP = 2
    assert UnaskedEmailGuard("a@x.com").allows() and UnaskedEmailGuard("b@x.com").allows()
    assert not UnaskedEmailGuard("c@x.com").allows()


def test_password_reset_stops_after_five_asks_from_one_connection(client, django_user_model, mailoutbox):
    django_user_model.objects.create_user("mia", email="mia@example.com", password="pw")
    for _ in range(7):
        client.post(reverse("password_reset"), {"email": "mia@example.com"})
    assert len(mailoutbox) == PER_ADDRESS_PER_DAY  # the address limit (5) and connection limit (5) both hold


def test_guide_email_not_sent_to_a_bounced_address(client, mailoutbox):
    EmailProblem.objects.create(email="a@example.com", kind="bounced", occurred_at=datetime.now(dt_timezone.utc))
    client.post("/free/manga-sound-effects/", {"first_name": "A", "email": "a@example.com", "website": ""})
    assert mailoutbox == []


def test_reaching_the_daily_cap_alerts_the_admins_once(settings, caplog):
    settings.UNASKED_EMAIL_DAILY_CAP = 1
    UnaskedEmailGuard("a@x.com").allows()
    for address in ("b@x.com", "c@x.com"):
        UnaskedEmailGuard(address).allows()
    errors = [r for r in caplog.records if r.levelname == "ERROR"]
    assert len(errors) == 1 and "Turnstile" in errors[0].getMessage()
