"""Wording on the home and progress pages that differs for a free learner and a student."""

import pytest

from accounts.models import User

pytestmark = pytest.mark.django_db


def logged_in(client, role) -> None:
    client.force_login(User.objects.create_user("mia", email="mia@example.com", password="pw", role=role))


def test_home_counts_new_cards_started_not_learned(client):
    logged_in(client, User.Role.LEARNER)
    page = client.get("/").content.decode()
    assert "new cards started today" in page and "new cards learned today" not in page


def test_a_learner_has_no_tutor_on_the_progress_page(client):
    logged_in(client, User.Role.LEARNER)
    page = client.get("/progress/").content.decode()
    assert "Your tutor sees" not in page and "How your flashcards are going" in page


def test_a_student_is_told_their_tutor_sees_the_same_numbers(client):
    logged_in(client, User.Role.STUDENT)
    assert "Your tutor sees the same numbers" in client.get("/progress/").content.decode()
