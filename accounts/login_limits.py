"""Login with a limit on wrong passwords (the site's login page and /admin/).

After FAILURES_ALLOWED wrong passwords in LOCK_FOR, from one connection or for one
email/username, further tries are refused until the window passes. A correct login
clears the account's count. Counts live in the cache, shared by both app copies.
"""

from django import forms
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.forms import AuthenticationForm
from django.core.cache import cache

from config.client_ip import client_ip

FAILURES_ALLOWED = 10
LOCK_FOR = 15 * 60  # seconds
LOCKED = ("Too many wrong passwords. Please wait 15 minutes and try again, "
          "or use “Forgot your password?” to choose a new one.")
WRONG = "That email (or username) and password don't match. Please try again."


class LoginAttempts:
    """Wrong-password counts for one request's connection and the name typed."""

    def __init__(self, request, username: str):
        self.keys = [f"login-fail:ip:{client_ip(request)}", f"login-fail:user:{(username or '').strip().lower()}"]

    def locked(self) -> bool:
        return any(cache.get(key, 0) >= FAILURES_ALLOWED for key in self.keys)

    def failed(self) -> None:
        for key in self.keys:
            cache.add(key, 0, LOCK_FOR)
            cache.incr(key)

    def succeeded(self) -> None:
        cache.delete(self.keys[1])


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
