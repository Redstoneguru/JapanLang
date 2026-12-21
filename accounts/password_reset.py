"""The "forgot your password?" email, tagged so Postmark's stats show it separately.

Django's PasswordResetForm builds and sends the email itself, so this form swaps in
our own builder. The email preview page uses the same builder.
"""

import logging

from django.contrib.auth import get_user_model
from django.contrib.auth.forms import PasswordResetForm
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.urls import reverse

from config.branded_email import BrandedEmail
from config.mail import tagged
from deliverability.guard import UnaskedEmailGuard
from leads.limits import RateLimit
from scheduling.emails import reply_to_addresses
from scheduling.feed import site_url

logger = logging.getLogger(__name__)
SUBJECT_TEMPLATE = "accounts/emails/password_reset_subject.txt"
BODY_TEMPLATE = "accounts/emails/password_reset"
TAG = "password-reset"
RESETS = RateLimit("password-resets", per_hour=5)  # per connection


def reset_email(context: dict, to_email: str, from_email: str | None = None) -> EmailMultiAlternatives:
    """The reset email for a context with user, protocol, domain, uid and token."""
    subject = "".join(render_to_string(SUBJECT_TEMPLATE, context).splitlines())
    email = BrandedEmail(BODY_TEMPLATE, context | {"reset_url": reset_url(context)})
    return tagged(email.message(subject, [to_email], reply_to_addresses(), from_email), TAG)


def reset_url(context: dict) -> str:
    """The link that opens "choose a new password": on SITE_URL like every other email's links,
    not on whatever host the request came in on."""
    path = reverse("password_reset_confirm", kwargs={"uidb64": context["uid"], "token": context["token"]})
    return site_url(path)


class TaggedPasswordResetForm(PasswordResetForm):
    """Django's reset form, sending our tagged email. Failures are logged, as Django does.

    Django skips accounts with no password yet; here those are students invited before
    students made their own accounts, so they're included: the link only goes to the account's own email."""

    def get_users(self, email):
        return get_user_model()._default_manager.filter(email__iexact=email, is_active=True).exclude(email="")

    def save(self, *args, request=None, **kwargs):
        """Nothing is sent once a connection has asked too often; the page looks the same either way."""
        if request is not None and not RESETS.allows(request):
            return None
        return super().save(*args, request=request, **kwargs)

    def send_mail(self, subject_template_name, email_template_name, context, from_email, to_email,
                  html_email_template_name=None):
        if not UnaskedEmailGuard(to_email).allows():
            return
        try:
            reset_email(context, to_email, from_email).send()
        except Exception:
            logger.exception("Failed to send password reset email to %s", context["user"].pk)
