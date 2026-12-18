"""When records get linked to an account (accounts/identity.py), seen from the pages and
actions that do it: sign-up, confirming an email, a guide's link, changing email, deleting
the account, and becoming a student."""

from datetime import timedelta
from urllib.parse import urlsplit

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.deletion import CANCEL_YOUR_TRIAL, delete_account, why_not_deletable
from accounts.forms import SettingsForm
from accounts.known_visitor import _has_account
from accounts.learners import make_student
from accounts.models import User
from accounts.proved_email import ProvedEmail
from accounts.verification import confirm_signed_in_owner, confirmed
from leads.confirm import confirm_url
from leads.guides import GUIDES
from leads.models import Lead
from scheduling.models import Lesson, Prospect

from .conftest import client_for

pytestmark = pytest.mark.django_db
GUIDE = GUIDES[0]
SIGNUP = {"first_name": "Mia", "email": "mia@gmail.com", "password": "Kana-2027!", "website": ""}


def learner(email="mia@gmail.com", confirmed_now=False) -> User:
    user = User.objects.create_user("mia", email=email, password="pw", role=User.Role.LEARNER)
    if confirmed_now:
        user.confirm_email()
    return user


def past_trial(email="mia@gmail.com", **extra) -> Prospect:
    prospect = Prospect.objects.create(name="Mia", email=email, **extra)
    start = timezone.now() - timedelta(days=3)
    Lesson.objects.create(start=start, end=start + timedelta(minutes=15), kind=Lesson.Kind.TRIAL, prospect=prospect)
    return prospect


def guide_lead(email="mia@gmail.com") -> Lead:
    return Lead.record(email, GUIDE.slug, "Mia", False, {})


# ---------- sign-up and confirming ----------
def test_signing_up_links_the_accounts_own_lead(client):
    client.post(reverse("signup"), SIGNUP)
    user = User.objects.get(email="mia@gmail.com")
    assert Lead.objects.get(guide=Lead.APP_SIGNUP).account == user


def test_confirming_the_email_links_earlier_trials_and_guides():
    prospect, lead = past_trial("m.i.a@gmail.com"), guide_lead("mia+pdf@gmail.com")
    user = learner()
    confirmed(user)
    assert Prospect.objects.get(pk=prospect.pk).account == user
    assert Lead.objects.get(pk=lead.pk).account == user


def test_a_guides_link_clicked_anywhere_joins_the_confirmed_account():
    user, lead = learner(confirmed_now=True), guide_lead("M.ia@gmail.com")
    Client().post(urlsplit(confirm_url(lead)).path)
    assert Lead.objects.get(pk=lead.pk).account == user


def test_a_guides_link_doesnt_join_an_unconfirmed_account():
    learner()
    lead = guide_lead()
    Client().post(urlsplit(confirm_url(lead)).path)
    assert Lead.objects.get(pk=lead.pk).account is None


def test_a_proved_email_counts_for_another_spelling(client):
    session = client.session
    ProvedEmail(session_holder(session)).remember("m.i.a@gmail.com")
    assert ProvedEmail(session_holder(session)).proves("mia@googlemail.com")


def session_holder(session):
    return type("Request", (), {"session": session})()


def test_a_trial_link_confirms_a_logged_in_account_under_another_spelling(rf):
    user = learner()
    request = rf.get("/")
    request.user = user
    confirm_signed_in_owner(request, "M.I.A+trial@gmail.com")
    user.refresh_from_db()
    assert user.email_confirmed


def test_sign_up_prefill_stays_away_from_an_address_with_an_account_in_any_spelling():
    learner("mia@gmail.com")
    assert _has_account("m.i.a@googlemail.com")


# ---------- changing email ----------
def test_changing_a_proved_email_keeps_what_was_under_it():
    user = learner(confirmed_now=True)
    lead = guide_lead()  # asked for after confirming, never linked until now
    form = SettingsForm({"email": "mia@example.com", "current_password": "pw", "new_cards_per_day": 10}, instance=user)
    assert form.is_valid()
    form.save()
    assert Lead.objects.get(pk=lead.pk).account == user


def test_changing_an_unproved_email_links_nothing():
    user = learner()
    lead = guide_lead()
    form = SettingsForm({"email": "mia@example.com", "current_password": "pw", "new_cards_per_day": 10}, instance=user)
    assert form.is_valid()
    form.save()
    assert Lead.objects.get(pk=lead.pk).account is None


# ---------- deleting ----------
def test_deleting_removes_records_under_an_old_address():
    user = learner(confirmed_now=True)
    prospect, lead = past_trial("old@example.com", account=user), guide_lead("old@example.com")
    Lead.objects.filter(pk=lead.pk).update(account=user)
    delete_account(user)
    assert not Prospect.objects.filter(pk=prospect.pk).exists()
    assert not Lead.objects.filter(pk=lead.pk).exists()


def test_an_unconfirmed_account_deletes_only_what_it_made():
    user = learner()
    own, someone_elses = past_trial(account=user), past_trial()
    delete_account(user)
    assert not Prospect.objects.filter(pk=own.pk).exists()
    assert Prospect.objects.filter(pk=someone_elses.pk).exists()


def test_a_coming_trial_booked_under_an_old_address_still_blocks_deleting():
    user = learner("new@example.com", confirmed_now=True)
    prospect = Prospect.objects.create(name="Mia", email="old@example.com", account=user)
    start = timezone.now() + timedelta(days=2)
    Lesson.objects.create(start=start, end=start + timedelta(minutes=15), kind=Lesson.Kind.TRIAL, prospect=prospect)
    assert why_not_deletable(user) == CANCEL_YOUR_TRIAL  # it's theirs, so the page links to it


# ---------- becoming a student ----------
def test_becoming_a_student_brings_trials_from_every_address():
    user = learner(confirmed_now=True)
    old, variant = past_trial("old@example.com", account=user), past_trial("m.i.a@gmail.com")
    make_student(user)
    assert set(Prospect.objects.filter(student=user)) == {old, variant}


def test_a_tutors_invitation_counts_under_another_spelling():
    past_trial("m.i.a@gmail.com", signup_link_sent_at=timezone.now())
    user = learner()
    assert confirmed(user) is True
    user.refresh_from_db()
    assert user.role == User.Role.STUDENT


def test_the_prospect_page_finds_the_account_a_booking_is_linked_to(tutor):
    user = learner("new@example.com")
    prospect = past_trial("old@example.com", account=user)
    page = client_for(tutor).get(reverse("prospect_detail", args=[prospect.pk])).content.decode()
    assert "Account made, email not confirmed" in page
