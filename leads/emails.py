"""The email that confirms a free-guide request and leads to the download.

Sent with the site's normal email settings: printed to the server log when email
isn't set up (local development). Failures are logged, never shown to the visitor.
"""

import logging

from django.conf import settings
from django.core.mail import EmailMessage
from django.template.loader import render_to_string

from config.mail import tagged
from scheduling.emails import reply_to_addresses, tutor_name

from .confirm import confirm_url
from .guides import Guide
from .models import Lead

logger = logging.getLogger(__name__)
TAG = "guide-confirm"


def confirmation_email(lead: Lead, guide: Guide) -> EmailMessage:
    context = {"lead": lead, "guide": guide, "confirm_url": confirm_url(lead), "tutor_name": tutor_name()}
    body = render_to_string("leads/emails/confirm.txt", context)
    subject = f"Your free guide: {guide.title}"
    msg = EmailMessage(subject, body, settings.DEFAULT_FROM_EMAIL, [lead.email], reply_to=reply_to_addresses())
    return tagged(msg, TAG)


def send_confirmation(lead: Lead, guide: Guide) -> None:
    try:
        confirmation_email(lead, guide).send()
    except Exception:  # the visitor still sees "check your inbox"; the error is in the log
        logger.exception("Couldn't send the guide email for lead %s", lead.pk)
