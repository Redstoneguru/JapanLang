"""Remember which post sent a visitor (UTM tags), so a lead can be traced back to it.

The tags are kept in the session from the first page with any, so they survive
clicking from the home page through to a guide's form. First visit wins.
"""

SESSION_KEY = "utm"
UTM_KEYS = ("utm_source", "utm_medium", "utm_campaign")
MAX_LENGTH = 100


def remember_utm(request) -> None:
    tags = {key: request.GET[key][:MAX_LENGTH] for key in UTM_KEYS if request.GET.get(key)}
    if tags and SESSION_KEY not in request.session:
        request.session[SESSION_KEY] = tags


def utm_for(request) -> dict:
    return dict(request.session.get(SESSION_KEY, {}))
