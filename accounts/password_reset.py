"""The "forgot your password?" email, tagged so Postmark's stats show it separately.

Django's PasswordResetForm builds and sends the email itself, so this form swaps in
our own builder. The email preview page uses the same builder.
"""

import logging

from django.contrib.auth import get_user_model
from django.contrib.auth.forms import PasswordResetForm
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

from config.mail import tagged
from scheduling.emails import reply_to_addresses

logger = logging.getLogger(__name__)
SUBJECT_TEMPLATE = "accounts/emails/password_reset_subject.txt"
BODY_TEMPLATE = "accounts/emails/password_reset.txt"
TAG = "password-reset"


def reset_email(context: dict, to_email: str, from_email: str | None = None) -> EmailMultiAlternatives:
    """The reset email for a context with user, protocol, domain, uid and token."""
    subject = "".join(render_to_string(SUBJECT_TEMPLATE, context).splitlines())
    body = render_to_string(BODY_TEMPLATE, context)
    msg = EmailMultiAlternatives(subject, body, from_email, [to_email], reply_to=reply_to_addresses())
    return tagged(msg, TAG)


class TaggedPasswordResetForm(PasswordResetForm):
    """Django's reset form, sending our tagged email. Failures are logged, as Django does.

    Django skips accounts with no password yet; here those are students whose invitation
    link ran out, so they're included: the link only ever goes to the account's own email."""

    def get_users(self, email):
        return get_user_model()._default_manager.filter(email__iexact=email, is_active=True).exclude(email="")

    def send_mail(self, subject_template_name, email_template_name, context, from_email, to_email,
                  html_email_template_name=None):
        try:
            reset_email(context, to_email, from_email).send()
        except Exception:
            logger.exception("Failed to send password reset email to %s", context["user"].pk)
