"""Email confirmation for accounts.

Someone proves they own an address by using a link we sent to it: the welcome email,
a free-guide email, a trial booking confirmation, or a choose/reset password link.
Until then the account works, but it isn't trusted with anything tied to that address
(trial bookings, or being taken on as a student; see accounts/student_accounts.py).
"""

from django.contrib.auth.forms import SetPasswordForm

from .models import User


def confirm_email_owner(email: str) -> None:
    """The account with this address (if any) has now proved it owns it."""
    user = User.objects.filter(email__iexact=email.strip()).exclude(email="").first() if email else None
    if user:
        user.confirm_email()


class ConfirmingSetPasswordForm(SetPasswordForm):
    """Choosing a password from an emailed link (invitation or reset) also confirms the email."""

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            user.confirm_email()
        return user
