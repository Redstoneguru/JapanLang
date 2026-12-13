"""The home page for visitors who aren't logged in, and the trial form filled in from a link."""

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse

User = get_user_model()
pytestmark = pytest.mark.django_db


def test_visitors_get_the_public_home_page_instead_of_the_login_page(client):
    response = client.get("/")
    assert response.status_code == 200 and "Take a free guide" in response.content.decode()


def test_logged_in_students_still_get_their_dashboard():
    student = User.objects.create_user("mia", password="pw")
    c = Client()
    c.force_login(student)
    page = c.get("/").content.decode()
    assert "Take a free guide" not in page and "Decks" in page


def test_trial_form_fills_in_where_the_visitor_came_from(client):
    page = client.get(reverse("trial_book") + "?from=Manga%20Sound%20Effects%20Decoded").content.decode()
    assert 'value="Manga Sound Effects Decoded"' in page


def test_trial_form_ignores_an_overlong_from(client):
    page = client.get(reverse("trial_book") + "?from=" + "x" * 300).content.decode()
    assert "x" * 201 not in page
