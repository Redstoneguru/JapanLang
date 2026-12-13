import pytest
from django.urls import reverse

from flashcards.models import DeckEnrollment
from scheduling.models import Prospect

from .conftest import client_for

pytestmark = pytest.mark.django_db


def upgrade(user, learner):
    return client_for(user).post(reverse("make_learner_a_student", args=[learner.pk]))


def test_tutor_home_lists_learners_separately(tutor, learner, student):
    page = client_for(tutor).get("/").content.decode()
    assert "Learners" in page and "mia@example.com" in page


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


def test_making_a_prospect_a_student_says_it_will_use_their_learner_account(tutor, learner):
    prospect = Prospect.objects.create(name="Mia", email="mia@example.com")
    page = client_for(tutor).get(reverse("student_list") + f"?prospect={prospect.pk}").content.decode()
    assert "already have a free flashcard account" in page and 'value="mia@example.com"' in page
