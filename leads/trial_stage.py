"""Where a learner's email stands with free trials, for deciding which nudge (if any) to show.

Matches the booking rules in scheduling/trials.py (the same lookup): one trial per email,
unless the tutor allows repeats.
"""

from datetime import date, datetime, timedelta

from scheduling.models import BookingSettings
from scheduling.trials import WeeklyTrialLimit, trials_for

NONE, BOOKED, HAD = "none", "booked", "had"


def trial_stage(email: str, now: datetime, account=None) -> str:
    """BOOKED: a trial is coming up (or waiting for its confirmation click). HAD: one is over.
    Counts the trials under this email in any spelling, and the account's own (accounts/identity.py)."""
    trials = trials_for(email, account)
    if trials.holding(now).filter(end__gt=now).exists():
        return BOOKED
    return HAD if trials.scheduled().filter(end__lte=now).exists() else NONE


def next_open_week(config: BookingSettings, now: datetime) -> date | None:
    """The Monday of the next week with free trials left, if this week's are all taken."""
    limit = WeeklyTrialLimit(config, now)
    full, this_week = limit.full_weeks(), limit.week_of(now)
    week = this_week
    while week in full:
        week += timedelta(days=7)
    return None if week == this_week else week
