"""The home page's activity grid: one square per study day for the last 26 weeks (GitHub style),
darker for more reviews, with month labels above and the streak as its caption. Phones show
only the last 16 weeks (static/css/app.css hides the older columns).

Days are study days (4am to 4am on the student's clock), the same as the stats and the
scheduler (dashboard/stats.py). Weeks run Sunday to Saturday, one column each.
"""

from collections import Counter
from datetime import timedelta
from functools import cached_property

from django.utils import timezone

from flashcards.models import Review
from flashcards.srs import study_date

from .stats import current_streak

WEEKS = 26
SHADES = (1, 10, 25, 50)  # reviews in a day for shades 1 to 4


class ActivityGrid:
    def __init__(self, student, now=None):
        self.student, self.now = student, now or timezone.now()
        self.today = study_date(self.now, student.study_zone)
        this_sunday = self.today - timedelta(days=(self.today.weekday() + 1) % 7)
        self.first_day = this_sunday - timedelta(weeks=WEEKS - 1)

    @cached_property
    def counts(self) -> dict:
        """Reviews per study day in the grid (one query)."""
        since = self.now - timedelta(weeks=WEEKS, days=1)
        reviewed = Review.objects.filter(student=self.student, reviewed_at__gte=since)
        days = Counter(study_date(when, self.student.study_zone) for when in reviewed.values_list("reviewed_at", flat=True))
        return {day: n for day, n in days.items() if day >= self.first_day}

    @property
    def cells(self) -> list:
        """Every day of the 16 weeks, oldest first; days after today are blank."""
        return [self._cell(self.first_day + timedelta(days=i)) for i in range(WEEKS * 7)]

    @property
    def weeks(self) -> list:
        """One column per week: its days, and the month's name above the week holding the 1st."""
        cells = self.cells
        columns = [cells[i:i + 7] for i in range(0, len(cells), 7)]
        return [{"label": _month_starting(days), "days": days} for days in columns]

    def _cell(self, day) -> dict:
        count = self.counts.get(day, 0)
        shade = sum(count >= n for n in SHADES)
        return {"day": day, "count": count, "shade": shade, "today": day == self.today, "future": day > self.today}

    @cached_property
    def streak(self) -> int:
        return current_streak(self.student, self.now)

    @property
    def days_studied(self) -> int:
        return len(self.counts)

    @property
    def caption(self) -> str:
        """The streak first; after a break, a fresh start rather than a reminder of the gap."""
        if self.streak:
            done = self.today in self.counts
            return f"🔥 {self.streak}-day streak · " + (_days(self.days_studied) if done else "study today to keep it going")
        if self.days_studied:
            return f"Welcome back: start a new run today · {_days(self.days_studied)}"
        return "Study today to start your streak"


def _month_starting(days: list) -> str:
    first = next((c["day"] for c in days if c["day"].day == 1), None)
    return first.strftime("%b") if first else ""


def _days(n: int) -> str:
    return f"{n} day{'' if n == 1 else 's'} studied"
