"""Becoming a student: students make their own account, and only a confirmed email becomes a student."""

import pytest
from django.urls import reverse

from accounts.models import User
from accounts.student_accounts import EmailNotConfirmed, invited_prospect, join_if_invited, link_trials, take_on_learner
from flashcards.models import DeckEnrollment
from scheduling.models import Prospect

from .conftest import client_for

pytestmark = pytest.mark.django_db


@pytest.fixture
def confirmed_learner(learner):
    learner.confirm_email()
    return learner


# ---------- the service ----------
def test_a_confirmed_learner_becomes_a_student_and_keeps_everything(confirmed_learner, hiragana):
    DeckEnrollment.enroll(confirmed_learner, hiragana)
    message = take_on_learner(confirmed_learner)
    confirmed_learner.refresh_from_db()
    assert confirmed_learner.role == User.Role.STUDENT and "is now a student" in message
    assert DeckEnrollment.objects.filter(student=confirmed_learner).exists()
    assert confirmed_learner.check_password("Kana-2027!") and User.objects.count() == 1


def test_an_unconfirmed_learner_cant_become_a_student(learner):
    with pytest.raises(EmailNotConfirmed, match="hasn't confirmed their email"):
        take_on_learner(learner)
    learner.refresh_from_db()
    assert learner.role == User.Role.LEARNER


def test_trial_bookings_with_their_email_move_to_the_account(confirmed_learner):
    prospect = Prospect.objects.create(name="Mia", email="MIA@example.com")
    take_on_learner(confirmed_learner)
    prospect.refresh_from_db()
    assert prospect.student == confirmed_learner and prospect.status == Prospect.Status.STUDENT


def test_the_given_prospect_is_linked_even_with_a_different_email(confirmed_learner):
    prospect = Prospect.objects.create(name="Mia", email="old@example.com")
    take_on_learner(confirmed_learner, prospect)
    prospect.refresh_from_db()
    assert prospect.student == confirmed_learner


def test_linking_trials_does_nothing_without_a_matching_booking(student):
    link_trials(student)
    assert not Prospect.objects.exists()


# ---------- joining by themselves after a sign-up link ----------
def test_an_invited_learner_joins_once_confirmed(learner):
    prospect = Prospect.objects.create(name="Mia", email="mia@example.com", signup_link_sent_at="2027-01-01T00:00Z")
    assert invited_prospect(learner) == prospect and not join_if_invited(learner)  # not confirmed yet
    learner.confirm_email()
    assert join_if_invited(learner)
    learner.refresh_from_db()
    prospect.refresh_from_db()
    assert learner.role == User.Role.STUDENT and prospect.student == learner


def test_a_learner_nobody_invited_stays_a_learner(confirmed_learner):
    Prospect.objects.create(name="Mia", email="mia@example.com")  # a trial, but no sign-up link sent
    assert not join_if_invited(confirmed_learner)
    confirmed_learner.refresh_from_db()
    assert confirmed_learner.role == User.Role.LEARNER


def test_joining_never_touches_a_student_or_tutor(student, tutor):
    Prospect.objects.create(name="Kai", email="kai@example.com", signup_link_sent_at="2027-01-01T00:00Z")
    student.confirm_email()
    assert not join_if_invited(student) and not join_if_invited(tutor)


# ---------- the Students page ----------
def test_the_page_explains_how_students_join_with_the_link_to_share(tutor):
    page = client_for(tutor).get(reverse("student_list")).content.decode()
    assert "How students join" in page and "/start/account/" in page
    assert "Add student" not in page and 'name="email"' not in page


def test_posting_to_the_page_makes_no_account(tutor):
    client_for(tutor).post(reverse("student_list"), {"name": "Ren", "email": "ren@example.com"})
    assert not User.objects.filter(email="ren@example.com").exists()


def test_the_page_lists_free_learners(tutor, learner, student):
    page = client_for(tutor).get(reverse("student_list")).content.decode()
    assert "Free learners" in page and "mia@example.com" in page


def test_the_page_says_when_there_are_no_learners(tutor, student):
    assert "Nobody has signed up for the free flashcards yet" in client_for(tutor).get(reverse("student_list")).content.decode()


def test_inactive_learners_are_not_listed(tutor, learner):
    learner.is_active = False
    learner.save()
    assert "mia@example.com" not in client_for(tutor).get(reverse("student_list")).content.decode()


# ---------- the learner's page ----------
def test_a_confirmed_learner_has_the_make_student_button(tutor, confirmed_learner):
    page = client_for(tutor).get(reverse("student_detail", args=[confirmed_learner.pk])).content.decode()
    assert reverse("make_learner_a_student", args=[confirmed_learner.pk]) in page


def test_an_unconfirmed_learner_shows_waiting_and_resend_instead(tutor, learner):
    page = client_for(tutor).get(reverse("student_detail", args=[learner.pk])).content.decode()
    assert reverse("make_learner_a_student", args=[learner.pk]) not in page
    assert "Waiting for them to confirm their email" in page and "Resend confirmation email" in page


def test_the_button_makes_a_confirmed_learner_a_student(tutor, confirmed_learner):
    response = client_for(tutor).post(reverse("make_learner_a_student", args=[confirmed_learner.pk]), follow=True)
    confirmed_learner.refresh_from_db()
    assert confirmed_learner.role == User.Role.STUDENT and "is now a student" in response.content.decode()


def test_the_server_refuses_an_unconfirmed_learner_too(tutor, learner, mailoutbox):
    response = client_for(tutor).post(reverse("make_learner_a_student", args=[learner.pk]), follow=True)
    learner.refresh_from_db()
    assert learner.role == User.Role.LEARNER and learner.check_password("Kana-2027!") and not mailoutbox
    assert "confirmed their email" in response.content.decode()


def test_only_the_tutor_can_make_students(student, confirmed_learner):
    assert client_for(student).post(reverse("make_learner_a_student", args=[confirmed_learner.pk])).status_code == 403
