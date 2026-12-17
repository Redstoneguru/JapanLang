"""The "confirm your email" email: its link, asking for it again, and the banner."""

from datetime import timedelta
from unittest import mock
from urllib.parse import urlsplit

import pytest
from django.core import signing
from django.urls import reverse

from accounts.email_confirmation import (
    SALT, ResendResult, confirmation_email, confirmation_url, resend_confirmation, user_for_code,
)
from accounts.models import User
from config.branded_email import html_part

from .conftest import client_for

pytestmark = pytest.mark.django_db


def code_of(url: str) -> str:
    return urlsplit(url).path.rstrip("/").split("/")[-1]


def link_in(message) -> str:
    return urlsplit(next(w for w in message.body.split() if "/confirm-email/" in w)).path


# ---------- the link ----------
def test_the_link_finds_its_account(learner):
    assert user_for_code(code_of(confirmation_url(learner))) == learner


def test_a_tampered_or_old_link_finds_nobody(learner):
    code = code_of(confirmation_url(learner))
    assert user_for_code(code + "x") is None
    with mock.patch("accounts.email_confirmation.LINK_WORKS_FOR", -1):
        assert user_for_code(code) is None


def test_a_link_stops_working_when_the_email_changes(learner):
    code = code_of(confirmation_url(learner))
    learner.email = "new@example.com"
    learner.save()
    assert user_for_code(code) is None


def test_a_link_for_an_inactive_account_finds_nobody(learner):
    code = signing.dumps({"u": learner.pk, "e": learner.email}, salt=SALT)
    learner.is_active = False
    learner.save()
    assert user_for_code(code) is None


# ---------- the email ----------
def test_the_email_is_branded_and_tagged(learner):
    msg = confirmation_email(learner)
    assert msg.to == ["mia@example.com"] and msg.tags == ["confirm-email"]
    assert "/confirm-email/" in msg.body and "Confirm my email" in html_part(msg)


# ---------- the link's page ----------
def test_opening_the_link_shows_a_button_and_confirms_nothing_yet(client, learner):
    page = client.get(reverse("confirm_email", args=[code_of(confirmation_url(learner))]))
    learner.refresh_from_db()
    assert page.status_code == 200 and "Confirm my email" in page.content.decode() and not learner.email_confirmed


def test_pressing_the_button_confirms(client, learner):
    response = client_for(learner).post(reverse("confirm_email", args=[code_of(confirmation_url(learner))]))
    learner.refresh_from_db()
    assert learner.email_confirmed and response.url == reverse("home")


def test_confirming_while_logged_out_goes_to_the_login_page(client, learner):
    response = client.post(reverse("confirm_email", args=[code_of(confirmation_url(learner))]))
    assert response.url == reverse("login")


def test_a_bad_link_says_so(client):
    response = client.get(reverse("confirm_email", args=["nonsense"]))
    assert response.status_code == 404 and "This link doesn't work" in response.content.decode()


# ---------- asking again ----------
def test_resend_sends_a_new_link(learner, mailoutbox):
    result = resend_confirmation(learner)
    assert result.outcome == ResendResult.SENT and result.ok and len(mailoutbox) == 1


def test_resend_is_limited_to_three_an_hour_per_account(learner, mailoutbox):
    outcomes = [resend_confirmation(learner).outcome for _ in range(4)]
    assert outcomes == [ResendResult.SENT] * 3 + [ResendResult.LIMITED] and len(mailoutbox) == 3


def test_nothing_is_sent_to_a_confirmed_or_emailless_account(learner, mailoutbox):
    learner.confirm_email()
    assert resend_confirmation(learner).outcome == ResendResult.NOTHING_TO_DO
    nobody = User.objects.create_user("x", password="pw", role=User.Role.LEARNER)
    assert resend_confirmation(nobody).outcome == ResendResult.NO_EMAIL and mailoutbox == []


def test_a_failed_send_says_so(learner):
    with mock.patch("accounts.email_confirmation.confirmation_email", side_effect=OSError):
        result = resend_confirmation(learner)
    assert not result.ok and "couldn't be sent" in result.message()


@pytest.mark.parametrize("outcome, for_tutor, text", [
    (ResendResult.SENT, False, "new confirmation link to mia@example.com"),
    (ResendResult.LIMITED, False, "several times in the last hour"),
    (ResendResult.NOTHING_TO_DO, False, "Your email is already confirmed"),
    (ResendResult.NOTHING_TO_DO, True, "Mia's email is already confirmed"),
])
def test_resend_messages(learner, outcome, for_tutor, text):
    assert text in ResendResult(outcome, learner).message(for_tutor)


# ---------- the banner and its button ----------
def test_an_unconfirmed_learner_sees_the_banner(learner):
    User.objects.filter(pk=learner.pk).update(date_joined=learner.date_joined - timedelta(days=2))  # first day is quiet
    page = client_for(learner).get(reverse("deck_list")).content.decode()
    assert "Please confirm your email address" in page and reverse("resend_my_confirmation") in page


def test_the_banner_goes_once_confirmed_and_the_tutor_never_sees_it(learner, tutor):
    learner.confirm_email()
    assert "Please confirm your email" not in client_for(learner).get(reverse("deck_list")).content.decode()
    assert "Please confirm your email" not in client_for(tutor).get(reverse("student_list")).content.decode()


def test_the_banner_button_resends_and_comes_back_to_the_page(learner, mailoutbox):
    response = client_for(learner).post(reverse("resend_my_confirmation"), {"next": "/decks/"})
    assert response.url == "/decks/" and len(mailoutbox) == 1 and mailoutbox[0].to == ["mia@example.com"]


def test_the_banner_button_never_redirects_off_site(learner, mailoutbox):
    response = client_for(learner).post(reverse("resend_my_confirmation"), {"next": "https://evil.example.com/"})
    assert response.url == reverse("home")


def test_the_emailed_link_confirms_the_account(client, learner, mailoutbox):
    client_for(learner).post(reverse("resend_my_confirmation"))
    client.post(link_in(mailoutbox[0]))
    learner.refresh_from_db()
    assert learner.email_confirmed


# ---------- the tutor's buttons ----------
def test_the_tutor_can_resend_from_a_students_page(tutor, learner, mailoutbox):
    response = client_for(tutor).post(reverse("resend_confirmation_for", args=[learner.pk]), follow=True)
    assert len(mailoutbox) == 1 and "new confirmation link to mia@example.com" in response.content.decode()


def test_only_the_tutor_can_resend_for_someone(learner, student, mailoutbox):
    assert client_for(student).post(reverse("resend_confirmation_for", args=[learner.pk])).status_code == 403
    assert mailoutbox == []


def test_changing_someones_email_sends_the_new_address_a_link(tutor, student, mailoutbox):
    student.confirm_email()
    data = {"email": "kai.new@example.com", "new_cards_per_day": 10, "is_active": "on", "notes": ""}
    response = client_for(tutor).post(reverse("student_detail", args=[student.pk]), data, follow=True)
    student.refresh_from_db()
    assert not student.email_confirmed and mailoutbox[0].to == ["kai.new@example.com"]
    assert "confirmation link to kai.new@example.com" in response.content.decode()


def test_saving_without_changing_the_email_sends_nothing(tutor, student, mailoutbox):
    data = {"email": "kai@example.com", "new_cards_per_day": 12, "is_active": "on", "notes": "Keen"}
    client_for(tutor).post(reverse("student_detail", args=[student.pk]), data)
    assert mailoutbox == []
