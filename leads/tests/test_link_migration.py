"""The migration that links records saved before accounts/identity.py existed."""

import importlib
from datetime import timedelta

import pytest
from django.apps import apps
from django.utils import timezone

from accounts.models import User
from leads.models import Lead
from scheduling.email_keys import email_key
from scheduling.models import Prospect

pytestmark = pytest.mark.django_db
migration = importlib.import_module("leads.migrations.0010_link_existing_records")


def account(email, confirmed=True, username="mia", role=User.Role.LEARNER) -> User:
    user = User.objects.create_user(username, email=email, password="pw", role=role)
    if confirmed:
        User.objects.filter(pk=user.pk).update(email_confirmed_at=timezone.now() - timedelta(days=1))
    return user


def run():
    migration.forwards(apps, None)


def test_a_converted_prospect_is_linked_to_its_student():
    student = account("mia@example.com", confirmed=False, role=User.Role.STUDENT)
    prospect = Prospect.objects.create(name="Mia", email="other@example.com", student=student)
    run()
    assert Prospect.objects.get(pk=prospect.pk).account == student


def test_a_sign_up_lead_is_linked_even_before_confirming():
    user = account("mia@example.com", confirmed=False)
    lead = Lead.objects.create(email="mia@example.com", first_name="Mia", guide=Lead.APP_SIGNUP)
    run()
    assert Lead.objects.get(pk=lead.pk).account == user


def test_records_under_a_confirmed_address_are_linked_in_any_spelling():
    user = account("mia@gmail.com")
    prospect = Prospect.objects.create(name="Mia", email="M.ia+trial@googlemail.com")
    lead = Lead.objects.create(email="mia@gmail.com", first_name="Mia", guide="kana")
    run()
    assert Prospect.objects.get(pk=prospect.pk).account == user
    assert Lead.objects.get(pk=lead.pk).account == user


def test_nothing_is_linked_by_an_unconfirmed_address_or_to_the_tutor():
    account("mia@example.com", confirmed=False)
    account("sensei@example.com", username="sensei", role=User.Role.TUTOR)
    for email in ("mia@example.com", "sensei@example.com"):
        Prospect.objects.create(name="x", email=email)
    run()
    assert not Prospect.objects.filter(account__isnull=False).exists()


def test_the_frozen_email_key_matches_the_live_one():
    for email in ("M.ia+x@googlemail.com", "Ben@Example.com", "m.ia@outlook.com"):
        assert migration.email_key(email) == email_key(email)
