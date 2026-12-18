"""The email a learner gets when the tutor presses "Make them a student" (on their page or a
trial's page): their account now has lessons and notes, and their progress is kept.

People who join through a sign-up link are told on screen as they confirm their email
(accounts/verification.confirmed_message), so only the tutor's button sends this.
"""

import logging

from django.urls import reverse

from config.branded_email import BrandedEmail
from config.mail import tagged
from deliverability.guard import UnaskedEmailGuard
from scheduling.emails import reply_to_addresses, tutor_name
from scheduling.feed import site_url

from .models import User

logger = logging.getLogger(__name__)
SUBJECT = "You're now a student: your lessons are in your account"
TAG = "student-welcome"


def student_welcome_email(user: User):
    context = {"user": user, "tutor_name": tutor_name(), "lessons_url": site_url(reverse("my_lessons")),
               "login_url": site_url(reverse("login"))}
    email = BrandedEmail("accounts/emails/student_welcome", context)
    return tagged(email.message(SUBJECT, [user.email], reply_to_addresses()), TAG)


def send_student_welcome(user: User) -> None:
    """Sent after the change is saved; a sending failure is logged and never undoes it."""
    if not user.email or not UnaskedEmailGuard(user.email).allows():
        return
    try:
        student_welcome_email(user).send()
    except Exception:
        logger.exception("Couldn't send the student welcome email to %s", user.pk)
