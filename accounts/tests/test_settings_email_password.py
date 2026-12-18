"""Changing the email you log in with needs your password; Settings says when it's unconfirmed."""

import pytest
from django.urls import reverse

from accounts.forms import SettingsForm
from accounts.impersonation import Impersonation

from .conftest import client_for

pytestmark = pytest.mark.django_db


def change(user, **extra):
    return client_for(user).post(reverse("settings"), {"email": "new@example.com", "new_cards_per_day": 10, **extra})


def test_without_the_password_the_email_stays(learner):
    response = change(learner)
    learner.refresh_from_db()
    assert response.status_code == 200 and learner.email == "mia@example.com"
    assert SettingsForm.WRONG_PASSWORD.split(".")[0].replace("'", "&#x27;") in response.content.decode()


def test_with_a_wrong_password_the_email_stays(learner):
    change(learner, current_password="nope")
    learner.refresh_from_db()
    assert learner.email == "mia@example.com"


def test_with_the_password_the_email_changes(learner):
    assert change(learner, current_password="Kana-2027!").status_code == 302
    learner.refresh_from_db()
    assert learner.email == "new@example.com"


def test_other_settings_need_no_password(learner):
    data = {"email": "mia@example.com", "new_cards_per_day": 25}
    assert client_for(learner).post(reverse("settings"), data).status_code == 302
    learner.refresh_from_db()
    assert learner.new_cards_per_day == 25


def test_the_tutor_viewing_as_a_student_isnt_asked(tutor, student):
    client = client_for(tutor)
    client.post(reverse("impersonate_start", args=[student.pk]))
    page = client.get(reverse("settings")).content.decode()
    assert 'name="current_password"' not in page
    client.post(reverse("settings"), {"email": "kai.new@example.com", "new_cards_per_day": 10})
    student.refresh_from_db()
    assert student.email == "kai.new@example.com"


def test_an_unconfirmed_email_is_shown_with_a_resend_button(learner):
    page = client_for(learner).get(reverse("settings")).content.decode()
    assert "confirmed yet: click the link" in page and reverse("resend_my_confirmation") in page


def test_a_confirmed_email_shows_no_notice(learner):
    learner.confirm_email()
    assert "confirmed yet" not in client_for(learner).get(reverse("settings")).content.decode()
