"""A refused form (stale security token) gets a friendly page, and logging out still works."""

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

pytestmark = pytest.mark.django_db
User = get_user_model()


def stale_client(user=None) -> Client:
    """A browser whose page holds an old token: the form's token doesn't match the cookie."""
    c = Client(enforce_csrf_checks=True)
    if user:
        c.force_login(user)
    c.get("/login/" if user is None else "/")
    return c


def test_stale_logout_offers_a_working_log_out_button():
    user = User.objects.create_user("aiko", password="pw-12345-x")
    c = stale_client(user)
    res = c.post("/logout/", {"csrfmiddlewaretoken": "x" * 64})
    page = res.content.decode()
    assert res.status_code == 403 and "Log out?" in page and 'name="csrfmiddlewaretoken"' in page
    token = page.split('name="csrfmiddlewaretoken" value="')[1].split('"')[0]
    c.post("/logout/", {"csrfmiddlewaretoken": token})
    assert "_auth_user_id" not in c.session


def test_stale_logout_when_already_logged_out():
    res = stale_client().post("/logout/", {"csrfmiddlewaretoken": "x" * 64})
    assert res.status_code == 403 and "You're already logged out" in res.content.decode()


def test_other_stale_forms_ask_to_reload():
    res = stale_client().post("/login/", {"csrfmiddlewaretoken": "x" * 64, "username": "a", "password": "b"})
    assert res.status_code == 403 and "This page was out of date" in res.content.decode()
