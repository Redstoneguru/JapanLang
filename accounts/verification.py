"""Email confirmation for accounts.

Someone proves they own an address by using a link we sent to it: the welcome email,
the "confirm your email" email (accounts/email_confirmation.py), a free-guide email, a
trial booking confirmation, or a password reset link. Until then the account works for
flashcards, but it isn't trusted with anything tied to that address: it can't become a
student (accounts/student_accounts.py), so it never gets someone else's lessons.

Confirming is also the moment an account the tutor is waiting for becomes a student:
someone they emailed a sign-up link after a trial (accounts/signup_links.py).
"""

from django.contrib.auth.forms import SetPasswordForm

from scheduling.email_keys import reaches_same_inbox

from .identity import Person
from .models import User
from .student_accounts import join_if_invited


def confirmed(user: User) -> bool:
    """They proved they own the account's address: their trial bookings and guide requests under
    it are now linked to the account (accounts/identity.py). True if that made them a student."""
    user.confirm_email()
    Person(user).link_proved()
    return join_if_invited(user)


def confirmed_message(joined: bool) -> str:
    """What the page says after a confirmation link."""
    return "Thanks, your email is confirmed." + (" You're now a student: your lessons are under Lessons." if joined else "")


def confirm_email_owner(email: str) -> bool:
    """The account with this address (if any) has now proved it owns it.

    Only for links that belong to the account itself (its welcome email). A link sent for
    something else (a trial, a free guide) uses confirm_signed_in_owner instead.
    """
    user = User.objects.filter(email__iexact=email.strip()).exclude(email="").first() if email else None
    return confirmed(user) if user else False


def confirm_signed_in_owner(request, email: str) -> bool:
    """A trial or free-guide link proves the address, but only for the account that is logged in.

    Anyone can sign up with someone else's address; if that person later clicks a trial or
    guide link in their own inbox, it must not confirm the stranger's account.
    """
    user = request.user
    owner = user.is_authenticated and reaches_same_inbox(user.email, email)
    return confirmed(user) if owner else False


class ConfirmingSetPasswordForm(SetPasswordForm):
    """Choosing a password from an emailed reset link also confirms the email."""

    def save(self, commit=True):
        user = super().save(commit=commit)
        if commit:
            confirmed(user)
        return user
