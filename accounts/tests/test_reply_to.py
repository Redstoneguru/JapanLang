"""Account emails (confirmation, sign-up link, welcome, password reset) reply to REPLY_TO_EMAIL when it's set."""

import pytest
from django.urls import reverse

from accounts.email_confirmation import confirmation_email
from accounts.models import User
from accounts.signup_links import signup_link_email
from scheduling.models import Prospect

pytestmark = pytest.mark.django_db
INBOX = "justin@japanlang.com"


@pytest.fixture(autouse=True)
def reply_to_inbox(settings):
    settings.REPLY_TO_EMAIL = INBOX


def test_confirmation_and_signup_link_reply_to_the_inbox():
    learner = User.objects.create_user("mia", email="mia@example.com", role=User.Role.LEARNER)
    assert confirmation_email(learner).reply_to == [INBOX]
    assert signup_link_email(Prospect(name="Mia", email="mia@example.com")).reply_to == [INBOX]


def test_password_reset_replies_to_the_inbox(client, learner, mailoutbox):
    client.post(reverse("password_reset"), {"email": learner.email})
    assert mailoutbox[0].reply_to == [INBOX]


def test_welcome_email_replies_to_the_inbox(client, mailoutbox):
    client.post(reverse("signup"), {"first_name": "Kai", "email": "kai@example.com", "password": "Hiragana-2027!", "website": ""})
    welcome = [m for m in mailoutbox if m.to == ["kai@example.com"]]
    assert welcome and all(m.reply_to == [INBOX] for m in welcome)
