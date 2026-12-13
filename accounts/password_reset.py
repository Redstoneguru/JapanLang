"""The "forgot your password?" email, tagged so Postmark's stats show it separately.

Django's PasswordResetForm builds and sends the email itself, so this form swaps in
our own builder. The email preview page uses the same builder.
"""

import logging

from django.contrib.auth.forms import PasswordResetForm
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

from config.mail import tagged

logger = logging.getLogger(__name__)
SUBJECT_TEMPLATE = "accounts/emails/password_reset_subject.txt"
BODY_TEMPLATE = "accounts/emails/password_reset.txt"
TAG = "password-reset"


def reset_email(context: dict, to_email: str, from_email: str | None = None) -> EmailMultiAlternatives:
    """The reset email for a context with user, protocol, domain, uid and token."""
    subject = "".join(render_to_string(SUBJECT_TEMPLATE, context).splitlines())
    body = render_to_string(BODY_TEMPLATE, context)
    return tagged(EmailMultiAlternatives(subject, body, from_email, [to_email]), TAG)


class TaggedPasswordResetForm(PasswordResetForm):
    """Django's reset form, sending our tagged email. Failures are logged, as Django does."""

    def send_mail(self, subject_template_name, email_template_name, context, from_email, to_email,
                  html_email_template_name=None):
        try:
            reset_email(context, to_email, from_email).send()
        except Exception:
            logger.exception("Failed to send password reset email to %s", context["user"].pk)
