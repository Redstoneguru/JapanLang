"""Learners delete their own account from Settings; students ask their tutor."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.deletion import ASK_THE_TUTOR, CANCEL_LESSON_FIRST, CANCEL_TRIAL_FIRST, CANCEL_YOUR_TRIAL, delete_account, why_not_deletable
from accounts.models import User
from flashcards.models import DeckEnrollment
from leads.models import Lead
from scheduling.models import Lesson, Prospect

from .conftest import client_for

pytestmark = pytest.mark.django_db
URL = reverse("delete_account")


def trial(email, days_from_now, account=None):
    start = timezone.now() + timedelta(days=days_from_now)
    prospect = Prospect.objects.create(name="Mia", email=email, account=account)
    return Lesson.objects.create(start=start, end=start + timedelta(minutes=15), kind=Lesson.Kind.TRIAL, prospect=prospect)


def test_learners_can_delete_their_account(learner):
    assert why_not_deletable(learner) == ""


def test_students_ask_their_tutor(student):
    assert why_not_deletable(student) == ASK_THE_TUTOR


def test_a_coming_trial_must_be_cancelled_first(learner):
    trial("MIA@example.com", 2)
    assert why_not_deletable(learner) == CANCEL_TRIAL_FIRST


def test_their_own_coming_trial_is_linked_from_the_block(learner):
    lesson = trial("mia@example.com", 2, account=learner)
    assert why_not_deletable(learner) == CANCEL_YOUR_TRIAL
    page = client_for(learner).get(URL).content.decode()
    assert reverse("trial_manage", args=[lesson.manage_token]) in page and "View or cancel your trial" in page
    assert "confirmation email" not in page


def test_a_trial_that_may_be_someone_elses_is_not_linked(learner):
    lesson = trial("MIA@example.com", 2)  # under their unconfirmed address, not booked from the account
    page = client_for(learner).get(URL).content.decode()
    assert "confirmation email" in page and str(lesson.manage_token) not in page


def test_deleting_removes_the_account_and_everything_under_its_email(learner, hiragana):
    learner.confirm_email()
    DeckEnrollment.enroll(learner, hiragana)
    Lead.objects.create(email="mia@example.com", first_name="Mia", guide="manga-sound-effects")
    trial("Mia@example.com", -3)
    Lead.objects.create(email="ben@example.com", first_name="Ben", guide="manga-sound-effects")
    delete_account(learner)
    assert not User.objects.filter(pk=learner.pk).exists() and not DeckEnrollment.objects.exists()
    assert list(Lead.objects.values_list("email", flat=True)) == ["ben@example.com"]
    assert not Prospect.objects.exists() and not Lesson.objects.exists()


def test_settings_links_learners_to_it(learner, student):
    assert URL in client_for(learner).get(reverse("settings")).content.decode()
    assert URL not in client_for(student).get(reverse("settings")).content.decode()


def test_the_page_needs_their_password(learner):
    c = client_for(learner)
    response = c.post(URL, {"password": "wrong"})
    assert response.status_code == 200 and "That isn&#x27;t your password." in response.content.decode()
    assert User.objects.filter(pk=learner.pk).exists()


def test_deleting_logs_them_out_and_goes_to_the_public_home_page(learner):
    c = client_for(learner)
    response = c.post(URL, {"password": "Kana-2027!"})
    assert response.url == reverse("home") and not User.objects.filter(pk=learner.pk).exists()
    assert "_auth_user_id" not in c.session


def test_students_see_why_not_and_nothing_is_deleted(student):
    page = client_for(student).post(URL, {"password": "pw"}).content.decode()
    assert "ask your tutor" in page and User.objects.filter(pk=student.pk).exists()


def test_the_tutor_viewing_as_a_learner_cant_delete_it(learner, tutor):
    c = client_for(tutor)
    c.post(reverse("impersonate_start", args=[learner.pk]))
    page = c.post(URL, {"password": "Kana-2027!"}).content.decode()
    assert "Only they can delete" in page and User.objects.filter(pk=learner.pk).exists()


def test_an_unconfirmed_account_leaves_records_under_its_email_alone(learner):
    """Anyone can sign up with someone else's address; deleting that account must not wipe their records."""
    Lead.objects.create(email="mia@example.com", first_name="Mia", guide="manga-sound-effects")
    trial("mia@example.com", -3)
    delete_account(learner)
    assert not User.objects.filter(pk=learner.pk).exists()
    assert Lead.objects.count() == 1 and Prospect.objects.count() == 1 and Lesson.objects.count() == 1


# ---------- F18: a paid lesson booked as a prospect ----------
def first_lesson(learner, days_from_now):
    start = timezone.now() + timedelta(days=days_from_now)
    prospect = Prospect.objects.create(name="Mia", email=learner.email, account=learner)
    return Lesson.objects.create(start=start, end=start + timedelta(hours=1), kind=Lesson.Kind.LESSON, prospect=prospect)


def test_a_coming_lesson_must_be_cancelled_first(learner):
    first_lesson(learner, 3)
    assert why_not_deletable(learner) == CANCEL_LESSON_FIRST


def test_the_lesson_is_not_deleted_when_they_try(learner):
    lesson = first_lesson(learner, 3)
    client_for(learner).post(URL, {"password": "Kana-2027!"})
    assert Lesson.objects.filter(pk=lesson.pk).exists()


def test_a_past_or_cancelled_lesson_does_not_block(learner):
    first_lesson(learner, -3)
    Lesson.objects.filter(pk=first_lesson(learner, 3).pk).update(status=Lesson.Status.CANCELLED)
    assert why_not_deletable(learner) == ""
