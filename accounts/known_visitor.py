"""The name and email of a visitor who booked a free trial in this browser, to fill in the
sign-up form for them (they've already told us both)."""

from scheduling.remembered_trial import remembered_trial

FIRST_NAME_MAX = 60


def known_details(request) -> dict:
    """{"first_name": ..., "email": ...} from their remembered trial, or {} if there's none."""
    lesson = remembered_trial(request)
    prospect = lesson.prospect if lesson else None
    if not prospect or not prospect.email:
        return {}
    return {"first_name": first_name(prospect.name), "email": prospect.email.strip().lower()}


def first_name(name: str) -> str:
    parts = (name or "").split()
    return parts[0][:FIRST_NAME_MAX] if parts else ""
