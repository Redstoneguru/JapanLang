"""Limits on emails a stranger can make the site send (trial and guide confirmations,
welcome emails, password resets), to protect the Postmark allowance and the sending reputation.

- never to an address that hard-bounced or marked us as spam (EmailProblem);
- at most PER_ADDRESS_PER_DAY to one address;
- at most UNASKED_EMAIL_DAILY_CAP (setting) of these emails a day in all.
Lesson emails to students, reminders and follow-ups aren't limited here.
"""

import logging

from django.conf import settings
from django.core.cache import cache
from django.utils import timezone

from .models import EmailProblem

logger = logging.getLogger(__name__)
PER_ADDRESS_PER_DAY = 5
TOO_MANY_TO_ADDRESS = "too many to this address today"
DAILY_LIMIT = "daily limit reached"
DAY = 24 * 60 * 60


def _count(key: str) -> int:
    return cache.get(key, 0)


def _add(key: str) -> None:
    cache.add(key, 0, DAY)
    cache.incr(key)


class UnaskedEmailGuard:
    def __init__(self, address: str):
        self.address = (address or "").strip().lower()
        self.day = timezone.now().date().isoformat()

    @property
    def keys(self) -> tuple[str, str]:
        return f"unasked-email:{self.day}:{self.address}", f"unasked-email:{self.day}:all"

    def why_not(self) -> str:
        """Why this email shouldn't be sent ("" if it may)."""
        per_address, total = self.keys
        if EmailProblem.objects.filter(email=self.address).exists():
            return "bounced or complained before"
        if _count(per_address) >= PER_ADDRESS_PER_DAY:
            return TOO_MANY_TO_ADDRESS
        return DAILY_LIMIT if _count(total) >= settings.UNASKED_EMAIL_DAILY_CAP else ""

    def allows(self) -> bool:
        """Counts the email if it may be sent; logs and returns False if not."""
        reason = self.why_not()
        if reason:
            logger.warning("Not sending to %s: %s", self.address, reason)
            if reason == DAILY_LIMIT:
                self._alert_once()
            return False
        for key in self.keys:
            _add(key)
        return True

    def _alert_once(self) -> None:
        """Logged as an error (so ADMINS get an email) the first time each day: until tomorrow
        nobody can confirm a free trial, which may mean fake bookings are using up the limit."""
        if cache.add(f"unasked-email:{self.day}:alerted", True, DAY):
            logger.error("The daily limit of %s unasked emails is used up: trial confirmations and sign-up emails "
                         "won't be sent until tomorrow. If bookings look fake, turn on Turnstile (TURNSTILE_* settings).",
                         settings.UNASKED_EMAIL_DAILY_CAP)
