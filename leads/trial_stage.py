"""Where a learner's email stands with free trials, for deciding which nudge (if any) to show.

Matches the booking rules in scheduling/trials.py: one trial per email, unless the tutor
allows repeats.
"""

from datetime import date, datetime, timedelta

from scheduling.models import BookingSettings, Lesson
from scheduling.trials import WeeklyTrialLimit

NONE, BOOKED, HAD = "none", "booked", "had"


def _trials(email: str):
    return Lesson.objects.filter(kind=Lesson.Kind.TRIAL, prospect__email__iexact=email)


def trial_stage(email: str, now: datetime) -> str:
    """BOOKED: a trial is coming up (or waiting for its confirmation click). HAD: one is over."""
    if not email:
        return NONE
    if _trials(email).holding(now).filter(end__gt=now).exists():
        return BOOKED
    return HAD if _trials(email).scheduled().filter(end__lte=now).exists() else NONE


def next_open_week(config: BookingSettings, now: datetime) -> date | None:
    """The Monday of the next week with free trials left, if this week's are all taken."""
    limit = WeeklyTrialLimit(config, now)
    full, this_week = limit.full_weeks(), limit.week_of(now)
    week = this_week
    while week in full:
        week += timedelta(days=7)
    return None if week == this_week else week
