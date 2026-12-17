"""After a trial: inviting someone to make their own account, so they can become a student.

The tutor never makes accounts. From a prospect's page they either make an existing,
confirmed account a student, resend its confirmation link, or (no account yet) email the
prospect a sign-up link. Signing up from it and confirming the email makes the account a
student account by itself (accounts/student_accounts.py, join_if_invited).
"""

import logging

from django.core.mail import EmailMessage
from django.urls import reverse
from django.utils import timezone
from django.utils.http import urlencode

from config.branded_email import BrandedEmail
from config.mail import tagged
from scheduling.emails import reply_to_addresses, tutor_name
from scheduling.email_keys import same_inbox
from scheduling.feed import site_url
from scheduling.models import Prospect

from .models import User
from .student_accounts import take_on_learner

logger = logging.getLogger(__name__)
SUBJECT = "Your next step: create your JapanLang account"
TAG = "signup-link"


def first_name(prospect: Prospect) -> str:
    return (prospect.name or "").strip().split(" ")[0]


def signup_url(prospect: Prospect) -> str:
    """The sign-up page, with their name and email already filled in."""
    query = urlencode({"first_name": first_name(prospect), "email": prospect.email})
    return site_url(reverse("signup")) + "?" + query


def signup_link_email(prospect: Prospect) -> EmailMessage:
    context = {"prospect": prospect, "greeting_name": first_name(prospect) or "there",
               "signup_url": signup_url(prospect), "tutor_name": tutor_name()}
    msg = BrandedEmail("accounts/emails/signup_link", context).message(SUBJECT, [prospect.email], reply_to_addresses())
    return tagged(msg, TAG)


def send_signup_link(prospect: Prospect) -> bool:
    """Emails the link and notes when. False (and logged) if it couldn't be sent."""
    try:
        signup_link_email(prospect).send()
    except Exception:
        logger.exception("Couldn't send the sign-up link to prospect %s", prospect.pk)
        return False
    prospect.signup_link_sent_at = timezone.now()
    prospect.save(update_fields=["signup_link_sent_at"])
    return True


class ProspectAccount:
    """Where a prospect stands on the way to becoming a student, for their page's buttons."""

    STUDENT, READY, UNCONFIRMED, NO_ACCOUNT = "student", "ready", "unconfirmed", "no_account"

    def __init__(self, prospect: Prospect):
        self.prospect = prospect
        self.account = prospect.student or self._linked(prospect) or self._account_with_email(prospect.email)

    @staticmethod
    def _linked(prospect: Prospect) -> User | None:
        """The account the booking is linked to (accounts/identity.py), unless it's the tutor's."""
        account = prospect.account
        return account if account and account.role in (User.Role.LEARNER, User.Role.STUDENT) else None

    @staticmethod
    def _account_with_email(email: str) -> User | None:
        """A learner's or student's account with this email, in any spelling (never the tutor's)."""
        return same_inbox(User.objects.filter(role__in=[User.Role.LEARNER, User.Role.STUDENT]), email).first()

    @property
    def state(self) -> str:
        if self.prospect.student_id:
            return self.STUDENT
        if self.account is None:
            return self.NO_ACCOUNT
        return self.READY if self.account.email_confirmed else self.UNCONFIRMED


INVITED, JOINED, NOTHING = "invited", "joined", "nothing"


def welcome_after_first_lesson(prospect: Prospect) -> str:
    """Booking a first paid lesson brings them into an account:

    - no account: the sign-up link, once (it counts as the tutor's invitation, so confirming
      their email makes them a student by itself) → INVITED;
    - their own confirmed account: it becomes a student account now, with this lesson → JOINED;
    - an unconfirmed account: nothing automatic, since anyone can sign up with any address;
      the tutor sees it on the prospect's page → NOTHING.
    """
    path = ProspectAccount(prospect)
    if path.state == ProspectAccount.READY:
        take_on_learner(path.account, prospect)
        return JOINED
    if path.state == ProspectAccount.NO_ACCOUNT and not prospect.signup_link_sent_at:
        return INVITED if send_signup_link(prospect) else NOTHING
    return NOTHING
