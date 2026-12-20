"""The home page's "Coming up" chart: how many reviews come due on each of the next 7 study
days, starting tomorrow (today's are on the study card). Study days run 4am to 4am on the
student's clock, as everywhere else (flashcards/srs.py).
"""

from collections import Counter
from datetime import timedelta
from functools import cached_property

from django.utils import timezone

from . import srs
from .next_reviews import learned_states

DAYS = 7


class ReviewForecast:
    def __init__(self, student, now=None):
        self.student, self.zone = student, student.study_zone
        self.tomorrow = srs.next_study_day(now or timezone.now(), self.zone)

    @cached_property
    def counts(self) -> Counter:
        """Reviews due per study day in the window (one query)."""
        due = learned_states(self.student).filter(due_at__gte=self.tomorrow, due_at__lt=self._end())
        return Counter(srs.study_date(when, self.zone) for when in due.values_list("due_at", flat=True))

    def _end(self):
        day = self.tomorrow
        for _ in range(DAYS):
            day = srs.next_study_day(day, self.zone)
        return day

    @property
    def days(self) -> list:
        first = srs.study_date(self.tomorrow, self.zone)
        dates = [first + timedelta(days=i) for i in range(DAYS)]
        tallest = max([self.counts[d] for d in dates] + [1])
        return [self._bar(d, i, tallest) for i, d in enumerate(dates)]

    def _bar(self, day, index, tallest) -> dict:
        count = self.counts[day]
        label = "Tmrw" if index == 0 else day.strftime("%a")
        return {"label": label, "count": count, "height": round(100 * count / tallest)}

    @property
    def total(self) -> int:
        return sum(self.counts.values())

    @property
    def summary(self) -> str:
        """For screen readers: every day's count."""
        return ", ".join(f"{b['label']} {b['count']}" for b in self.days)
