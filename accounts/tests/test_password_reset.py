import re
from unittest.mock import patch

import pytest
from django.urls import reverse

pytestmark = pytest.mark.django_db


def reset_link(client, mailoutbox, email="mia@example.com") -> str:
    client.post(reverse("password_reset"), {"email": email})
    return re.search(r"https?://[^/]+(/password/reset/\S+)", mailoutbox[0].body).group(1)


def test_asking_for_a_reset_emails_a_link(client, learner, mailoutbox):
    response = client.post(reverse("password_reset"), {"email": "mia@example.com"})
    assert response.url == reverse("password_reset_done") and len(mailoutbox) == 1
    assert "Reset your JapanLang password" == mailoutbox[0].subject


def test_the_email_never_mentions_a_username(client, learner, mailoutbox):
    client.post(reverse("password_reset"), {"email": "mia@example.com"})
    text, html = mailoutbox[0].body, mailoutbox[0].alternatives[0][0]
    for body in (text, html):
        assert "username" not in body and "log in with this email address" in body


def test_unknown_emails_get_the_same_page_and_no_email(client, mailoutbox):
    response = client.post(reverse("password_reset"), {"email": "nobody@example.com"})
    assert response.url == reverse("password_reset_done") and not mailoutbox


def test_the_link_sets_a_new_password_and_logs_them_in(client, learner, mailoutbox):
    form_url = client.get(reset_link(client, mailoutbox), follow=True).redirect_chain[-1][0]
    response = client.post(form_url, {"new_password1": "Katakana-2028!", "new_password2": "Katakana-2028!"})
    learner.refresh_from_db()
    assert response.url == "/" and learner.check_password("Katakana-2028!")


def test_the_reset_email_is_tagged_and_comes_from_the_site(client, learner, mailoutbox, settings):
    client.post(reverse("password_reset"), {"email": "mia@example.com"})
    assert mailoutbox[0].tags == ["password-reset"] and mailoutbox[0].from_email == settings.DEFAULT_FROM_EMAIL


def test_a_sending_failure_is_logged_not_shown(client, learner, caplog):
    with patch("django.core.mail.EmailMultiAlternatives.send", side_effect=OSError("Postmark down")):
        response = client.post(reverse("password_reset"), {"email": "mia@example.com"})
    assert response.url == reverse("password_reset_done") and "Failed to send password reset email" in caplog.text


def test_the_reset_link_uses_site_url_not_the_request_host(client, learner, mailoutbox, settings):
    settings.SITE_URL = "https://japanlang.com"
    client.post(reverse("password_reset"), {"email": "mia@example.com"})
    assert "https://japanlang.com/password/reset/" in mailoutbox[0].body
