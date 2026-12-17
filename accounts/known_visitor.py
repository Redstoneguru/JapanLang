"""The name and email of a visitor who booked a free trial, or confirmed a free guide, in this
browser, to fill in the sign-up form for them (they've already told us both). Not when that
email already has an account: the form would only refuse it, and it may be someone else's on
a shared computer."""

from django.contrib.auth import get_user_model

from leads.remembered_lead import remembered_lead
from scheduling.email_keys import same_inbox
from scheduling.remembered_trial import remembered_trial

FIRST_NAME_MAX = 60


def known_details(request) -> dict:
    """{"first_name": ..., "email": ...} from their remembered trial, else their remembered
    guide, or {} if there's neither."""
    name, email = _from_trial(request) or _from_guide(request) or ("", "")
    if not email or _has_account(email):
        return {}
    return {"first_name": first_name(name), "email": email.strip().lower()}


def _from_trial(request) -> tuple[str, str] | None:
    lesson = remembered_trial(request)
    prospect = lesson.prospect if lesson else None
    return (prospect.name, prospect.email) if prospect and prospect.email else None


def _from_guide(request) -> tuple[str, str] | None:
    lead = remembered_lead(request)
    return (lead.first_name, lead.email) if lead else None


def _has_account(email: str) -> bool:
    return same_inbox(get_user_model().objects.all(), email.strip()).exists()


def first_name(name: str) -> str:
    parts = (name or "").split()
    return parts[0][:FIRST_NAME_MAX] if parts else ""
