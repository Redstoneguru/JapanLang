"""Login with a limit on wrong passwords (the site's login page and /admin/).

Two counts, each over LOCK_FOR:
- per connection: FAILURES_ALLOWED wrong passwords, then that connection waits;
- per account: ACCOUNT_FAILURES_ALLOWED, from any connections, then the account waits.

The account count is kept under the account itself, so its username and its email (in
any capitals) share one count. It is set well above one connection's allowance, so a
stranger can't lock someone out with a handful of wrong guesses, while a guesser spread
over many connections is still stopped. A correct login clears the account's count.
Counts live in the cache, shared by both app copies.
"""

from django import forms
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.forms import AuthenticationForm
from django.core.cache import cache
from django.db.models import Q

from config.client_ip import client_ip

from .models import User

FAILURES_ALLOWED = 10
ACCOUNT_FAILURES_ALLOWED = 50
LOCK_FOR = 15 * 60  # seconds
LOCKED = ("Too many wrong passwords. Please wait 15 minutes and try again, "
          "or use “Forgot your password?” to choose a new one.")
WRONG = "That email (or username) and password don't match. Please try again."


def account_key(typed: str) -> str:
    """One name for the account behind what was typed (its username or email), so every
    spelling shares a count. Names that match no account are counted as typed."""
    typed = (typed or "").strip().lower()
    if not typed:
        return "name:"
    pks = list(User.objects.filter(Q(username__iexact=typed) | Q(email__iexact=typed)).values_list("pk", flat=True)[:2])
    return f"pk:{pks[0]}" if len(pks) == 1 else f"name:{typed}"


class LoginAttempts:
    """Wrong-password counts for one request's connection and the account named."""

    def __init__(self, request, username: str):
        self.account = f"login-fail:user:{account_key(username)}"
        self.limits = {f"login-fail:ip:{client_ip(request)}": FAILURES_ALLOWED, self.account: ACCOUNT_FAILURES_ALLOWED}

    def locked(self) -> bool:
        return any(cache.get(key, 0) >= limit for key, limit in self.limits.items())

    def failed(self) -> None:
        for key in self.limits:
            cache.add(key, 0, LOCK_FOR)
            cache.incr(key)

    def succeeded(self) -> None:
        cache.delete(self.account)


class LimitedLoginMixin:
    """For Django's login forms: refuse while locked, count wrong passwords."""

    def clean(self):
        attempts = LoginAttempts(self.request, self.data.get("username", ""))
        if attempts.locked():
            raise forms.ValidationError(LOCKED, code="locked")
        try:
            cleaned = super().clean()
        except forms.ValidationError:
            attempts.failed()
            raise
        attempts.succeeded()
        return cleaned


class LimitedLoginForm(LimitedLoginMixin, AuthenticationForm):
    error_messages = {**AuthenticationForm.error_messages, "invalid_login": WRONG}


class LimitedAdminLoginForm(LimitedLoginMixin, AdminAuthenticationForm):
    pass
