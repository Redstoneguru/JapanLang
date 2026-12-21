"""The email that confirms a free-guide request and leads to the download.

Sent with the site's normal email settings: printed to the server log when email
isn't set up (local development). Failures are logged, never shown to the visitor.
"""

import logging

from django.core.mail import EmailMessage

from config.branded_email import BrandedEmail
from config.mail import tagged
from deliverability.guard import UnaskedEmailGuard
from scheduling.emails import reply_to_addresses, tutor_name

from .confirm import confirm_url
from .guides import Guide
from .models import Lead
from .newsletter import should_ask

logger = logging.getLogger(__name__)
TAG = "guide-confirm"


def confirmation_email(lead: Lead, guide: Guide) -> EmailMessage:
    context = {"lead": lead, "guide": guide, "confirm_url": confirm_url(lead), "tutor_name": tutor_name(),
               "ask_newsletter": should_ask(lead)}
    subject = f"Your free guide: {guide.title}"
    msg = BrandedEmail("leads/emails/confirm", context).message(subject, [lead.email], reply_to_addresses())
    return tagged(msg, TAG)


def send_confirmation(lead: Lead, guide: Guide) -> None:
    if not UnaskedEmailGuard(lead.email).allows():
        return
    try:
        confirmation_email(lead, guide).send()
    except Exception:  # the visitor still sees "check your inbox"; the error is in the log
        logger.exception("Couldn't send the guide email for lead %s", lead.pk)
