"""Remember which post sent a visitor (UTM tags), so a lead can be traced back to it.

The tags are kept in the session from the first page with any, so they survive
clicking from the home page through to a guide's form. First visit wins.

A trial booking is tagged by its own link when it has tags (e.g. an in-app nudge's
?utm_source=app), so the funnel page can show which nudge led to the booking.
"""

from .models import FunnelCount

SESSION_KEY = "utm"
VISIT_COUNTED = "visit_counted"
UTM_KEYS = ("utm_source", "utm_medium", "utm_campaign")
MAX_LENGTH = 100


def tags_in(request) -> dict:
    return {key: request.GET[key][:MAX_LENGTH] for key in UTM_KEYS if request.GET.get(key)}


def remember_utm(request) -> None:
    tags = tags_in(request)
    if tags and SESSION_KEY not in request.session:
        request.session[SESSION_KEY] = tags


def utm_for(request) -> dict:
    return dict(request.session.get(SESSION_KEY, {}))


def booking_utm(request) -> dict:
    """Tags for a trial booking: its own link's if it has any, else the first visit's."""
    return {key: "" for key in UTM_KEYS} | (tags_in(request) or utm_for(request))


def count_visit(request) -> None:
    """Counts a visitor once per browser session, under the post that brought them.
    Logged-in people aren't new visitors."""
    if request.user.is_authenticated or request.session.get(VISIT_COUNTED):
        return
    remember_utm(request)
    request.session[VISIT_COUNTED] = True
    FunnelCount.add(FunnelCount.Event.VISIT, utm_for(request))
