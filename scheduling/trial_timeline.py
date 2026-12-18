"""Where a confirmed trial is in time, for its page (the link in every trial email):
still coming up, or over, with the way on to a first lesson."""

from datetime import datetime

from django.utils import timezone

from .followups import past_trial
from .models import REMIND_BEFORE, Lesson


class TrialTimeline:
    def __init__(self, lesson: Lesson, now: datetime | None = None):
        self.lesson = lesson
        self.now = now or timezone.now()

    @property
    def is_over(self) -> bool:
        return self.lesson.is_scheduled and self.lesson.end <= self.now

    @property
    def first_lesson_trial(self) -> Lesson | None:
        """The trial whose link opens the first-lesson page, once it's over (not for students)."""
        return past_trial(self.lesson.manage_token) if self.is_over else None

    @property
    def gets_two_day_reminder(self) -> bool:
        """Only a trial booked more than 48 hours ahead gets one (reminders.two_days_before)."""
        return self.lesson.created_at <= self.lesson.start - REMIND_BEFORE
