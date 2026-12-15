"""Invitation emails: a new student chooses their own password from a link.

The link is Django's password-reset link, so it stops working once they've set a
password, and after PASSWORD_RESET_TIMEOUT (7 days).
"""

import logging

from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.mail import EmailMessage
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from config.mail import tagged
from scheduling.emails import reply_to_addresses
from scheduling.feed import site_url

logger = logging.getLogger(__name__)
SUBJECT = "Your Japanese lessons account is ready"
TAG = "invite"


def invite_url(user) -> str:
    uid = urlsafe_base64_encode(force_bytes(user.pk))
    return site_url(reverse("welcome", args=[uid, default_token_generator.make_token(user)]))


def invite_email(user, link: str | None = None) -> EmailMessage:
    context = {"user": user, "link": link or invite_url(user)}
    body = render_to_string("accounts/emails/invite.txt", context)
    msg = EmailMessage(SUBJECT, body, settings.DEFAULT_FROM_EMAIL, [user.email], reply_to=reply_to_addresses())
    return tagged(msg, TAG)


def send_invite(user) -> bool:
    """Email the invitation. Returns False (and logs why) if it couldn't be sent."""
    try:
        invite_email(user).send()
    except Exception:
        logger.exception("Couldn't send the invitation to %s", user.username)
        return False
    return True
