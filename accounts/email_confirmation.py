"""The "confirm your email address" email, sent again on request.

The welcome email confirms a new learner's address. This email is for later: the
learner asks for the link again (the banner in the app), the tutor resends it from the
student's page, or the tutor changes someone's email and the new address must be proved.

The link is signed with the account and the email it was sent to, so it stops working
if the email changes again, and after LINK_WORKS_FOR.
"""

import logging
from datetime import timedelta

from django.core import signing
from django.core.mail import EmailMessage
from django.urls import reverse

from config.branded_email import BrandedEmail
from config.mail import tagged
from leads.limits import RateLimit
from scheduling.emails import reply_to_addresses, tutor_name
from scheduling.feed import site_url

from .models import User

logger = logging.getLogger(__name__)
SALT = "accounts.confirm-email"
LINK_WORKS_FOR = timedelta(days=7)
SUBJECT = "Please confirm your email address"
TAG = "confirm-email"
RESENDS = RateLimit("confirm-email-resends", per_hour=3)  # per account, whoever asks


def confirmation_url(user: User) -> str:
    code = signing.dumps({"u": user.pk, "e": user.email.lower()}, salt=SALT)
    return site_url(reverse("confirm_email", args=[code]))


def user_for_code(code: str) -> User | None:
    """The account a link is for, if the link is genuine, recent, and its email is still the account's."""
    try:
        data = signing.loads(code, salt=SALT, max_age=LINK_WORKS_FOR)
    except signing.BadSignature:
        return None
    return User.objects.filter(pk=data.get("u"), email__iexact=data.get("e", ""), is_active=True).first()


def confirmation_email(user: User, link: str | None = None) -> EmailMessage:
    context = {"user": user, "confirm_url": link or confirmation_url(user), "tutor_name": tutor_name()}
    msg = BrandedEmail("accounts/emails/confirm_email", context).message(SUBJECT, [user.email], reply_to_addresses())
    return tagged(msg, TAG)


def send_confirmation(user: User) -> bool:
    """Emails the link. False (and logged) if it couldn't be sent."""
    try:
        confirmation_email(user).send()
    except Exception:
        logger.exception("Couldn't send the confirmation email to %s", user.pk)
        return False
    return True


class ResendResult:
    """What happened when someone asked for the link again, as a message for the page."""

    SENT, LIMITED, FAILED, NOTHING_TO_DO, NO_EMAIL = "sent", "limited", "failed", "nothing", "no-email"

    def __init__(self, outcome: str, user: User):
        self.outcome, self.user = outcome, user

    @property
    def ok(self) -> bool:
        return self.outcome in (self.SENT, self.NOTHING_TO_DO)

    def message(self, for_tutor: bool = False) -> str:
        who = f"{self.user.name}'s" if for_tutor else "your"
        return {
            self.SENT: f"We've sent a new confirmation link to {self.user.email}. It works for 7 days.",
            self.LIMITED: "A link was sent several times in the last hour. Please check the inbox (and spam folder) "
                          "or try again later.",
            self.FAILED: "The confirmation email couldn't be sent. Please try again later.",
            self.NOTHING_TO_DO: f"{who.capitalize()} email is already confirmed.",
            self.NO_EMAIL: "There's no email address on this account to send a link to.",
        }[self.outcome]


def resend_confirmation(user: User) -> ResendResult:
    """Sends the link again, a few times an hour at most per account."""
    if not user.email:
        return ResendResult(ResendResult.NO_EMAIL, user)
    if user.email_confirmed:
        return ResendResult(ResendResult.NOTHING_TO_DO, user)
    if not RESENDS.allows_key(user.pk):
        return ResendResult(ResendResult.LIMITED, user)
    return ResendResult(ResendResult.SENT if send_confirmation(user) else ResendResult.FAILED, user)
