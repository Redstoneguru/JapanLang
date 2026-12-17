"""The name and email of a visitor who booked a free trial in this browser, to fill in the
sign-up form for them (they've already told us both). Not when that email already has an
account: the form would only refuse it, and it may be someone else's on a shared computer."""

from django.contrib.auth import get_user_model

from scheduling.email_keys import same_inbox
from scheduling.remembered_trial import remembered_trial

FIRST_NAME_MAX = 60


def known_details(request) -> dict:
    """{"first_name": ..., "email": ...} from their remembered trial, or {} if there's none."""
    lesson = remembered_trial(request)
    prospect = lesson.prospect if lesson else None
    if not prospect or not prospect.email or _has_account(prospect.email):
        return {}
    return {"first_name": first_name(prospect.name), "email": prospect.email.strip().lower()}


def _has_account(email: str) -> bool:
    return same_inbox(get_user_model().objects.all(), email.strip()).exists()


def first_name(name: str) -> str:
    parts = (name or "").split()
    return parts[0][:FIRST_NAME_MAX] if parts else ""
