"""Pages for logged-in people: closing a learner's nudge bar, and the tutor's funnel page."""

from datetime import timedelta

from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.permissions import tutor_required

from .funnel import STEPS, FunnelReport
from .nudges import Nudges

RANGES = ((30, "Last 30 days"), (90, "Last 90 days"), (365, "Last 12 months"), (0, "All time"))
DEFAULT_DAYS = 90


@require_POST
@login_required
def close_nudge_bar(request):
    """The ✕ on a learner's home page bar: it stays away for a week."""
    Nudges.for_request(request).close_bar()
    return redirect("home")


def _days(request) -> int:
    try:
        days = int(request.GET.get("days", DEFAULT_DAYS))
    except ValueError:
        return DEFAULT_DAYS
    return days if days in dict(RANGES) else DEFAULT_DAYS


@login_required
@tutor_required
def funnel_stats(request):
    days = _days(request)
    report = FunnelReport(timezone.now() - timedelta(days=days) if days else None)
    rows = report.rows
    return render(request, "leads/funnel.html", {
        "steps": [label for _, label in STEPS], "rows": rows, "total": report.total(rows), "days": days,
        "ranges": RANGES, "app_trials": report.app_trials(), "start_steps": report.start_steps(),
    })
