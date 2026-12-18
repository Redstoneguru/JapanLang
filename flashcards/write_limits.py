"""Hourly limits on how fast one account can write, next to the storage caps in limits.py.

Anyone can sign up, so a script with a free account mustn't be able to fill the database
(saving a deck's cards thousands of times, or sending endless answers). Each limit is far
above what a person studying or editing could reach. The tutor has none.
"""

from rest_framework.exceptions import Throttled

from leads.limits import RateLimit

PER_HOUR = {
    "card-saves": 120,  # the deck editor's Save button
    "decks": 30,
    "reviews": 3000,  # about one answer a second for an hour
    "study-starts": 300,
}
LIMITS = {kind: RateLimit(f"writes-{kind}", per_hour=n) for kind, n in PER_HOUR.items()}
TOO_FAST = "You're doing that very fast. Please wait a little and try again."


def allows_write(user, kind: str) -> bool:
    """Counts one write of this kind for the account; False once its hour's allowance is used up."""
    return user.is_tutor or LIMITS[kind].allows_key(user.pk)


def require_write_room(user, kind: str) -> None:
    """For the API: refuse with 429 Too Many Requests once the allowance is used up."""
    if not allows_write(user, kind):
        raise Throttled(detail=TOO_FAST)
