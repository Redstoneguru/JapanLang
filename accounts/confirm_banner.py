"""When to show the "Please confirm your email address" banner.

Confirming blocks nothing a learner does on their first day (it only matters for linking a
trial booking and becoming a student), and the welcome email already asks for it. So the
banner stays out of the way on the first day, and Close hides it for a week. The template
also gives way to any message on the page (templates/base.html): one notice at a time.
"""

from datetime import datetime, timedelta

from django.utils import timezone

QUIET_FIRST = timedelta(days=1)
CLOSED_FOR = timedelta(days=7)
SESSION_KEY = "confirm_banner_closed_until"


class ConfirmBanner:
    def __init__(self, request, now: datetime | None = None):
        self.request, self.user = request, request.user
        self.now = now or timezone.now()

    def shows(self) -> bool:
        return self._unconfirmed() and not self._first_day() and not self._closed()

    def close(self) -> None:
        self.request.session[SESSION_KEY] = (self.now + CLOSED_FOR).isoformat()

    def _unconfirmed(self) -> bool:
        user = self.user
        return user.is_authenticated and not user.is_tutor and bool(user.email) and not user.email_confirmed

    def _first_day(self) -> bool:
        return self.now - self.user.date_joined < QUIET_FIRST

    def _closed(self) -> bool:
        until = self.request.session.get(SESSION_KEY)
        return bool(until) and datetime.fromisoformat(until) > self.now
