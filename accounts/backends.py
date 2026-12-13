"""Log in with an email address as well as a username.

Students made by the tutor have a username; learners who sign up themselves only
know their email. If two accounts share an email, email login is refused for it
(the username still works), so nobody can land in the wrong account.
"""

from django.contrib.auth.backends import ModelBackend

from .models import User


class EmailOrUsernameBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if username and "@" in username:
            username = self._username_for_email(username) or username
        return super().authenticate(request, username=username, password=password, **kwargs)

    @staticmethod
    def _username_for_email(email: str) -> str | None:
        matches = list(User.objects.filter(email__iexact=email.strip()).values_list("username", flat=True)[:2])
        return matches[0] if len(matches) == 1 else None
