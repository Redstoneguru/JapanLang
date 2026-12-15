"""Email confirmation: which links confirm an account, and what an unconfirmed account can't do."""

import importlib
from unittest import mock
from urllib.parse import urlsplit

import pytest
from django.apps import apps
from django.urls import reverse

from accounts.forms import StudentNotesForm
from accounts.models import User
from accounts.verification import confirm_email_owner
from leads.confirm import confirm_url
from leads.models import Lead
from scheduling.models import Prospect

from .conftest import client_for

pytestmark = pytest.mark.django_db
SIGNUP = {"first_name": "Eve", "email": "mia@example.com", "password": "Squat-pass-2027", "website": ""}
MIGRATION = importlib.import_module("accounts.migrations.0005_email_confirmed_unique_email")


def link_path(message, marker) -> str:
    return urlsplit(next(w for w in message.body.split() if marker in w)).path


def choose_password(client, message, marker="/password/reset/"):
    form_url = client.get(link_path(message, marker)).url  # Django swaps the token for a session
    return client.post(form_url, {"new_password1": "a-Long-pass-123", "new_password2": "a-Long-pass-123"})


# ---------- what confirms an email ----------
def test_a_new_learner_is_not_confirmed_until_they_click_the_welcome_link(client, mailoutbox):
    client.post(reverse("signup"), {**SIGNUP, "email": "new@example.com"})
    user = User.objects.get(email="new@example.com")
    assert not user.email_confirmed
    client.post(urlsplit(confirm_url(Lead.objects.get())).path)
    user.refresh_from_db()
    assert user.email_confirmed


def test_confirming_a_free_guide_confirms_the_logged_in_account_with_that_email(client, learner):
    lead = Lead.record("MIA@example.com", "manga-sound-effects", "Mia", False, {})
    client.force_login(learner)
    client.post(urlsplit(confirm_url(lead)).path)
    learner.refresh_from_db()
    assert learner.email_confirmed


def test_a_guide_link_never_confirms_someone_elses_account(client, learner):
    """Someone signed up with Mia's address; Mia confirming her guide must not confirm their account."""
    lead = Lead.record("mia@example.com", "manga-sound-effects", "Mia", False, {})
    client.post(urlsplit(confirm_url(lead)).path)
    learner.refresh_from_db()
    assert not learner.email_confirmed


def test_a_guide_link_doesnt_confirm_a_different_logged_in_account(client, learner, student):
    lead = Lead.record("mia@example.com", "manga-sound-effects", "Mia", False, {})
    client.force_login(student)
    client.post(urlsplit(confirm_url(lead)).path)
    learner.refresh_from_db()
    assert not learner.email_confirmed


def test_resetting_a_password_from_the_email_confirms_it(client, learner, mailoutbox):
    client.post(reverse("password_reset"), {"email": "mia@example.com"})
    choose_password(client, mailoutbox[0])
    learner.refresh_from_db()
    assert learner.email_confirmed


def test_confirm_email_owner_ignores_blank_and_unknown_emails(learner):
    confirm_email_owner("")
    confirm_email_owner("nobody@example.com")
    learner.refresh_from_db()
    assert not learner.email_confirmed


def test_confirming_twice_keeps_the_first_time(learner):
    learner.confirm_email()
    first = learner.email_confirmed_at
    learner.confirm_email()
    assert learner.email_confirmed_at == first


# ---------- an unconfirmed account can't take anyone's lessons ----------
def test_a_squatter_cant_become_a_student_or_get_the_trials(client, tutor, mailoutbox):
    client.post(reverse("signup"), SIGNUP)  # someone signs up with Mia's email
    squatter = User.objects.get(email="mia@example.com")
    prospect = Prospect.objects.create(name="Mia", email="mia@example.com")
    client_for(tutor).post(reverse("make_learner_a_student", args=[squatter.pk]))
    squatter.refresh_from_db()
    prospect.refresh_from_db()
    assert squatter.role == User.Role.LEARNER and prospect.student is None


def test_the_tutor_sees_who_hasnt_confirmed(tutor, learner):
    c = client_for(tutor)
    assert "not confirmed" in c.get(reverse("student_list")).content.decode()
    assert "Email not confirmed" in c.get(reverse("student_detail", args=[learner.pk])).content.decode()
    learner.confirm_email()
    assert "Email not confirmed" not in c.get(reverse("student_detail", args=[learner.pk])).content.decode()


# ---------- students invited before they made their own accounts ----------
@pytest.fixture
def passwordless():
    student = User.objects.create_user("ren", email="ren@example.com", role=User.Role.STUDENT)
    student.set_unusable_password()
    student.save()
    return student


def test_an_invited_student_without_a_password_can_use_forgot_password(client, passwordless, mailoutbox):
    client.post(reverse("password_reset"), {"email": "REN@example.com"})
    assert len(mailoutbox) == 1 and mailoutbox[0].to == ["ren@example.com"]


def test_inactive_accounts_still_get_no_reset_email(client, passwordless, mailoutbox):
    passwordless.is_active = False
    passwordless.save()
    client.post(reverse("password_reset"), {"email": "ren@example.com"})
    assert mailoutbox == []


def test_the_old_invitation_pages_are_gone():
    from django.urls import NoReverseMatch
    for name in ("welcome", "resend_invite"):
        with pytest.raises(NoReverseMatch):
            reverse(name, args=["x", "y"] if name == "welcome" else [1])


# ---------- one account per email ----------
def test_the_tutor_cant_give_a_student_an_email_someone_else_uses(learner, student):
    form = StudentNotesForm({"email": "MIA@example.com", "new_cards_per_day": 10, "is_active": "on"}, instance=student)
    assert not form.is_valid() and "already uses this email" in form.errors["email"][0]


def test_changing_a_students_email_needs_confirming_again(student):
    student.confirm_email()
    form = StudentNotesForm({"email": "kai.new@example.com", "new_cards_per_day": 10, "is_active": "on"}, instance=student)
    form.save()
    student.refresh_from_db()
    assert student.email == "kai.new@example.com" and not student.email_confirmed


def test_saving_the_same_email_keeps_it_confirmed(student):
    student.confirm_email()
    StudentNotesForm({"email": "KAI@example.com", "new_cards_per_day": 10, "is_active": "on"}, instance=student).save()
    student.refresh_from_db()
    assert student.email_confirmed


def test_two_sign_ups_racing_for_one_email_get_the_normal_message(client):
    from django.db import IntegrityError
    with mock.patch("accounts.views.sign_up", side_effect=IntegrityError):
        page = client.post(reverse("signup"), {**SIGNUP, "email": "race@example.com"}).content.decode()
    assert "already an account with this email" in page


# ---------- telling strangers which emails have accounts ----------
def test_only_a_few_already_registered_answers_an_hour(client, learner):
    answers = [client.post(reverse("signup"), SIGNUP).content.decode() for _ in range(6)]
    assert all("already an account with this email" in page for page in answers[:5])
    assert "already an account" not in answers[5] and "too many sign-ups" in answers[5]


# ---------- the migration ----------
def test_the_migration_trusts_tutor_made_accounts_and_learners_who_confirmed_a_lead(tutor, student, learner):
    other = User.objects.create_user("zoe", email="zoe@example.com", password="pw", role=User.Role.LEARNER)
    Lead.record("zoe@example.com", "manga-sound-effects", "Zoe", False, {}).confirm()
    User.objects.update(email_confirmed_at=None)
    MIGRATION.mark_known_emails_confirmed(apps, None)
    confirmed = set(User.objects.filter(email_confirmed_at__isnull=False).values_list("username", flat=True))
    assert confirmed == {tutor.username, student.username, other.username}


def test_the_migration_passes_without_duplicate_emails(learner, student):
    MIGRATION.refuse_duplicate_emails(apps, None)
