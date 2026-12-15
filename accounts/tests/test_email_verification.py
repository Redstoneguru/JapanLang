"""Email confirmation: which links confirm an account, and what an unconfirmed account can't do."""

import importlib
from unittest import mock
from urllib.parse import urlsplit

import pytest
from django.apps import apps
from django.urls import reverse

from accounts.forms import StudentNotesForm
from accounts.models import User
from accounts.student_accounts import add_student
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


def choose_password(client, message, marker="/welcome/"):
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


def test_confirming_a_free_guide_confirms_the_account_with_that_email(client, learner):
    lead = Lead.record("MIA@example.com", "manga-sound-effects", "Mia", False, {})
    client.post(urlsplit(confirm_url(lead)).path)
    learner.refresh_from_db()
    assert learner.email_confirmed


def test_choosing_a_password_from_an_invitation_confirms_the_email(client, mailoutbox):
    student = add_student("Ren", "ren@example.com").student
    choose_password(client, mailoutbox[0])
    student.refresh_from_db()
    assert student.email_confirmed and student.check_password("a-Long-pass-123")


def test_resetting_a_password_from_the_email_confirms_it(client, learner, mailoutbox):
    client.post(reverse("password_reset"), {"email": "mia@example.com"})
    choose_password(client, mailoutbox[0], "/password/reset/")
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


# ---------- an unconfirmed account goes to the inbox owner ----------
def test_a_squatters_account_is_handed_to_the_inbox_owner_with_the_trials(client, mailoutbox):
    client.post(reverse("signup"), SIGNUP)  # someone signs up with Mia's email
    squatter = User.objects.get(email="mia@example.com")
    prospect = Prospect.objects.create(name="Mia", email="mia@example.com")
    mailoutbox.clear()
    added = add_student("Mia", "mia@example.com", prospect)
    squatter.refresh_from_db()
    assert added.handed_over and added.invited and not squatter.has_usable_password()
    assert mailoutbox[0].to == ["mia@example.com"] and "/welcome/" in mailoutbox[0].body
    assert client.get(reverse("deck_list")).url.startswith(reverse("login"))  # the squatter is signed out
    assert "new password to choose" in added.message


def test_a_confirmed_learner_keeps_their_password_when_taken_on(learner, mailoutbox):
    learner.confirm_email()
    added = add_student("Mia", "mia@example.com")
    learner.refresh_from_db()
    assert not added.handed_over and learner.check_password("Kana-2027!") and not mailoutbox


def test_the_make_student_button_hands_over_an_unconfirmed_account_too(tutor, learner, mailoutbox):
    client_for(tutor).post(reverse("make_learner_a_student", args=[learner.pk]))
    learner.refresh_from_db()
    assert learner.role == User.Role.STUDENT and not learner.has_usable_password() and len(mailoutbox) == 1


def test_a_handover_whose_email_fails_says_so(learner):
    with mock.patch("accounts.student_accounts.send_invite", return_value=False):
        added = add_student("Mia", "mia@example.com")
    assert added.handed_over and not added.invited and "couldn't be sent" in added.message


def test_the_tutor_sees_who_hasnt_confirmed(tutor, learner):
    c = client_for(tutor)
    assert "not confirmed" in c.get(reverse("student_list")).content.decode()
    assert "Email not confirmed" in c.get(reverse("student_detail", args=[learner.pk])).content.decode()
    learner.confirm_email()
    assert "Email not confirmed" not in c.get(reverse("student_detail", args=[learner.pk])).content.decode()


# ---------- invitations that ran out ----------
def test_an_invited_student_can_use_forgot_password(client, mailoutbox):
    add_student("Ren", "ren@example.com")
    mailoutbox.clear()
    client.post(reverse("password_reset"), {"email": "REN@example.com"})
    assert len(mailoutbox) == 1 and mailoutbox[0].to == ["ren@example.com"]


def test_inactive_accounts_still_get_no_reset_email(client, mailoutbox):
    student = add_student("Ren", "ren@example.com").student
    student.is_active = False
    student.save()
    mailoutbox.clear()
    client.post(reverse("password_reset"), {"email": "ren@example.com"})
    assert mailoutbox == []


def test_the_tutor_can_resend_an_invitation(tutor, mailoutbox):
    student = add_student("Ren", "ren@example.com").student
    c = client_for(tutor)
    assert "Resend invitation" in c.get(reverse("student_detail", args=[student.pk])).content.decode()
    mailoutbox.clear()
    c.post(reverse("resend_invite", args=[student.pk]))
    assert len(mailoutbox) == 1 and "/welcome/" in mailoutbox[0].body


def test_no_resend_for_someone_who_has_a_password(tutor, learner, mailoutbox):
    c = client_for(tutor)
    assert "Resend invitation" not in c.get(reverse("student_detail", args=[learner.pk])).content.decode()
    c.post(reverse("resend_invite", args=[learner.pk]))
    assert mailoutbox == []


def test_a_failed_resend_says_so(tutor, mailoutbox):
    student = add_student("Ren", "ren@example.com").student
    with mock.patch("accounts.views.send_invite", return_value=False):
        response = client_for(tutor).post(reverse("resend_invite", args=[student.pk]), follow=True)
    assert "couldn&#x27;t be sent" in response.content.decode()


def test_only_the_tutor_can_resend(learner, student):
    assert client_for(student).post(reverse("resend_invite", args=[learner.pk])).status_code == 403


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
