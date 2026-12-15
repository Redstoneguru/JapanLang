from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from flashcards.models import DeckEnrollment
from scheduling.models import Lesson, Prospect

from .conftest import client_for

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def confirmed(learner):
    """Only a confirmed email can become a student (accounts/tests/test_student_accounts.py)."""
    learner.confirm_email()


def upgrade(user, learner):
    return client_for(user).post(reverse("make_learner_a_student", args=[learner.pk]))


def test_tutor_home_lists_recently_active_learners_separately(tutor, learner, student):
    client_for(learner)  # a login sets last_login
    learner.last_login = timezone.now()
    learner.save(update_fields=["last_login"])
    page = client_for(tutor).get("/").content.decode()
    assert "Learners" in page and "mia@example.com" in page


def test_tutor_home_leaves_out_learners_who_havent_logged_in_lately(tutor, learner):
    learner.last_login = timezone.now() - timezone.timedelta(days=40)
    learner.save(update_fields=["last_login"])
    assert "mia@example.com" not in client_for(tutor).get("/").content.decode()


def test_tutor_can_open_a_learners_page_with_a_make_student_button(tutor, learner):
    page = client_for(tutor).get(reverse("student_detail", args=[learner.pk])).content.decode()
    assert "Make them a student" in page


def test_making_them_a_student_keeps_their_account_and_decks(tutor, learner, hiragana):
    DeckEnrollment.enroll(learner, hiragana)
    response = upgrade(tutor, learner)
    learner.refresh_from_db()
    assert response.url == reverse("student_detail", args=[learner.pk]) and not learner.is_learner
    assert DeckEnrollment.objects.filter(student=learner, deck=hiragana).exists()


def test_their_trial_bookings_are_linked(tutor, learner):
    prospect = Prospect.objects.create(name="Mia", email="MIA@example.com")
    upgrade(tutor, learner)
    prospect.refresh_from_db()
    assert prospect.student == learner and prospect.status == Prospect.Status.STUDENT


def test_only_the_tutor_can_do_it(learner, student):
    assert upgrade(student, learner).status_code == 403


def test_a_prospects_page_offers_their_confirmed_learner_account(tutor, learner):
    prospect = Prospect.objects.create(name="Mia", email="mia@example.com")
    start = timezone.now() - timedelta(days=1)
    Lesson.objects.create(kind=Lesson.Kind.TRIAL, prospect=prospect, start=start, end=start + timedelta(minutes=15))
    page = client_for(tutor).get(reverse("prospect_detail", args=[prospect.pk])).content.decode()
    assert reverse("prospect_make_student", args=[prospect.pk]) in page
