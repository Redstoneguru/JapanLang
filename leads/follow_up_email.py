"""One follow-up email (leads/follow_up.py), built from its pair of templates.

It goes on the "broadcast" mailer (Postmark's Broadcast stream), from BROADCAST_FROM_EMAIL,
with replies to the tutor, the unsubscribe link and header, and the postal address.
"""

import logging
from urllib.parse import urlencode

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.urls import reverse

from accounts.models import User
from config.branded_email import BrandedEmail
from config.email_config import BROADCAST
from config.mail import tagged
from flashcards.models import Review
from scheduling.email_keys import same_inbox
from scheduling.emails import reply_to_addresses, tutor_name
from scheduling.feed import site_url
from scheduling.models import BookingSettings

from .follow_up import Step
from .guides import GUIDES
from .models import Lead
from .profile import TUTOR
from .unsubscribe import headers, unsubscribe_url

logger = logging.getLogger(__name__)
TEMPLATE_DIR = "leads/emails/follow_up/"


def trial_url(lead: Lead, step: Step) -> str:
    """The booking page, tagged with the post that brought them, so /funnel/ credits it."""
    tags = {"utm_source": lead.utm_source or "email", "utm_medium": f"email-day-{step.day}",
            "utm_campaign": lead.utm_campaign or "follow-up", "from": "Follow-up email"}
    return f"{site_url(reverse('trial_book'))}?{urlencode(tags)}"


def their_account(email: str) -> User | None:
    return same_inbox(User.objects.filter(is_active=True), email).first()


def cards_studied(account: User | None) -> int:
    return Review.objects.filter(student=account).values("card").distinct().count() if account else 0


class FollowUpEmail:
    def __init__(self, lead: Lead, step: Step):
        self.lead, self.step = lead, step

    def context(self) -> dict:
        account = their_account(self.lead.email)
        return {
            "lead": self.lead, "step": self.step, "guide": next((g for g in GUIDES if g.slug == self.lead.guide), None),
            "tutor": TUTOR, "tutor_name": tutor_name(), "testimonial": TUTOR.featured_testimonial,
            "trial_minutes": BookingSettings.load().trial_minutes, "trial_url": trial_url(self.lead, self.step),
            "has_account": account is not None, "cards_studied": cards_studied(account),
            "flashcards_url": site_url(reverse("start")), "unsubscribe_url": unsubscribe_url(self.lead.email),
            "postal_address": settings.POSTAL_ADDRESS,
        }

    def message(self) -> EmailMultiAlternatives:
        context = self.context()
        email = BrandedEmail(TEMPLATE_DIR + self.step.template, context)
        msg = email.message(self.step.subject, [self.lead.email], reply_to_addresses(), settings.BROADCAST_FROM_EMAIL)
        msg.extra_headers.update(headers(context["unsubscribe_url"]))
        return tagged(msg, f"follow-up-day-{self.step.day}")

    def send(self) -> bool:
        """True once sent. A failure is logged, and the email is tried again next run."""
        try:
            self.message().send(using=BROADCAST)
        except Exception:
            logger.exception("Couldn't send follow-up day %s to lead %s", self.step.day, self.lead.pk)
            return False
        return True
