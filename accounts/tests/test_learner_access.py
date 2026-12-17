import pytest
from django.urls import reverse

from documents.models import Document

from leads.tests.conftest import make_returning

from .conftest import client_for

pytestmark = pytest.mark.django_db


def test_learners_nav_has_flashcards_and_a_trial_link_but_no_lessons_or_notes(learner):
    page = client_for(learner).get("/").content.decode()
    assert reverse("deck_list") in page and reverse("my_progress") in page and "Free trial lesson" in page
    assert f'href="{reverse("document_list")}"' not in page and f'href="{reverse("my_lessons")}"' not in page


def test_learners_home_nudges_towards_a_trial_instead_of_lessons_and_notes(learner, hiragana):
    page = client_for(make_returning(learner, hiragana)).get("/").content.decode()
    assert "Want to say these words out loud?" in page
    assert "Lesson notes" not in page and "No lesson booked yet" not in page


@pytest.mark.parametrize("url_name", ["document_list", "document_new", "my_lessons", "book_lesson"])
def test_lesson_pages_send_learners_to_the_trial_page(learner, url_name):
    response = client_for(learner).get(reverse(url_name))
    assert response.status_code == 302 and response.url == reverse("trial_book")


def test_learners_cant_open_a_note(learner, student):
    doc = Document.objects.create(student=student, title="Lesson 1")
    assert client_for(learner).get(reverse("document_detail", args=[doc.pk])).url == reverse("trial_book")


def test_learners_get_the_trial_page_filled_in_not_the_paid_lesson_page(learner):
    response = client_for(learner).get(reverse("trial_book"))
    page = response.content.decode()
    assert response.status_code == 200 and 'value="Mia"' in page and 'value="mia@example.com"' in page


def test_tutored_students_still_go_to_their_lesson_booking(student):
    assert client_for(student).get(reverse("trial_book")).url == reverse("book_lesson")


def test_students_still_see_lessons_and_notes(student):
    page = client_for(student).get("/").content.decode()
    assert "Lesson notes" in page and "Want to say these words out loud?" not in page


def test_learners_can_use_decks_and_study(learner, hiragana):
    c = client_for(learner)
    assert c.get(reverse("deck_list")).status_code == 200 and c.get(reverse("study")).status_code == 200
