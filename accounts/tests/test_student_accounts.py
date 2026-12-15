"""Adding a student with just a name and an email: new accounts are invited, learners upgraded."""

from unittest import mock

import pytest
from django.urls import reverse

from accounts.forms import AddStudentForm
from accounts.models import User
from accounts.student_accounts import AddedStudent, add_student, link_trials, new_student
from flashcards.models import DeckEnrollment
from scheduling.models import Prospect

from .conftest import client_for

pytestmark = pytest.mark.django_db


def add(tutor, **data):
    return client_for(tutor).post(reverse("student_list"), {"name": "Ren", "email": "ren@example.com", **data})


# ---------- the service ----------
def test_a_new_student_has_no_password_and_logs_in_by_email(mailoutbox):
    added = add_student("Ren Sato", "  REN@example.com ")
    student = added.student
    assert student.role == User.Role.STUDENT and student.email == "ren@example.com" and student.name == "Ren Sato"
    assert not student.has_usable_password() and student.username == "ren.sato"
    assert added.invited and not added.upgraded and mailoutbox[0].to == ["ren@example.com"]


def test_a_learner_with_that_email_is_upgraded_not_duplicated(learner, hiragana, mailoutbox):
    learner.confirm_email()
    DeckEnrollment.enroll(learner, hiragana)
    added = add_student("Someone", "MIA@example.com")
    learner.refresh_from_db()
    assert added.upgraded and added.student == learner and learner.role == User.Role.STUDENT
    assert DeckEnrollment.objects.filter(student=learner).exists() and not mailoutbox
    assert learner.check_password("Kana-2027!") and User.objects.count() == 1


def test_trial_bookings_with_their_email_move_to_the_new_account(mailoutbox):
    prospect = Prospect.objects.create(name="Ren", email="REN@example.com")
    student = add_student("Ren", "ren@example.com").student
    prospect.refresh_from_db()
    assert prospect.student == student and prospect.status == Prospect.Status.STUDENT


def test_the_given_prospect_is_linked_even_with_a_different_email(mailoutbox):
    prospect = Prospect.objects.create(name="Ren", email="old@example.com")
    student = add_student("Ren", "ren@example.com", prospect).student
    prospect.refresh_from_db()
    assert prospect.student == student


def test_linking_trials_does_nothing_without_a_matching_booking():
    student = new_student("Ren", "ren@example.com")
    link_trials(student)
    assert not Prospect.objects.exists()


def test_a_name_with_nothing_usable_still_gets_a_username():
    assert new_student("!!!", "!!!@example.com").username == "student"


def test_a_failed_invitation_is_reported():
    with mock.patch("accounts.student_accounts.send_invite", return_value=False):
        added = add_student("Ren", "ren@example.com")
    assert not added.invited and "couldn't be sent" in added.message


@pytest.mark.parametrize("upgraded, invited, text", [
    (True, False, "keep their progress"), (False, True, "emailed them a link"), (False, False, "couldn't be sent"),
])
def test_messages_say_what_happened(student, upgraded, invited, text):
    assert text in AddedStudent(student, upgraded, invited).message


# ---------- the form ----------
def test_the_form_refuses_an_email_a_student_or_the_tutor_already_uses(student, tutor):
    for email in ("KAI@example.com", "sensei@example.com"):
        form = AddStudentForm({"name": "X", "email": email})
        assert not form.is_valid() and "already uses this email" in form.errors["email"][0]


def test_the_form_accepts_a_learners_email(learner):
    assert AddStudentForm({"name": "Mia", "email": "mia@example.com"}).is_valid()


# ---------- the Students page ----------
def test_adding_a_student_opens_their_page_with_a_message(tutor, mailoutbox):
    c = client_for(tutor)
    response = c.post(reverse("student_list"), {"name": "Ren", "email": "ren@example.com"})
    student = User.objects.get(email="ren@example.com")
    assert response.url == reverse("student_detail", args=[student.pk])
    page = c.get(response.url).content.decode()
    assert "emailed them a link to choose a password" in page


def test_the_page_lists_free_learners_with_a_make_student_button(tutor, learner, student):
    page = client_for(tutor).get(reverse("student_list")).content.decode()
    assert "Free learners" in page and "mia@example.com" in page
    assert reverse("make_learner_a_student", args=[learner.pk]) in page


def test_the_page_says_when_there_are_no_learners(tutor, student):
    assert "Nobody has signed up for the free flashcards yet" in client_for(tutor).get(reverse("student_list")).content.decode()


def test_inactive_learners_are_not_listed(tutor, learner):
    learner.is_active = False
    learner.save()
    assert "mia@example.com" not in client_for(tutor).get(reverse("student_list")).content.decode()


def test_only_the_tutor_can_add_students(student, mailoutbox):
    assert add(student).status_code == 403 and not User.objects.filter(email="ren@example.com").exists()
