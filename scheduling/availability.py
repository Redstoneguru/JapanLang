"""Work out which start times are free to book.

For each day in the booking window: take the tutor's open hours, remove time
off and existing lessons (plus the break around them), and offer every start
time on the hour where a whole lesson fits. Nothing before now + notice.

Free trials can instead be packed into the last hour of each block, and can be
limited per week (see trials.py).
"""

from datetime import UTC, date, datetime, timedelta

from django.utils import timezone

from .models import BookingSettings, Lesson, TimeOff, WeeklyAvailability
from .series import SeriesExtender
from .trials import WeeklyTrialLimit, end_of_block_starts

Interval = tuple[datetime, datetime]


def overlaps(start: datetime, end: datetime, busy: list[Interval]) -> bool:
    return any(start < b_end and end > b_start for b_start, b_end in busy)


def merge_intervals(intervals: list[Interval]) -> list[Interval]:
    """Overlapping or touching blocks as one (09–12 and 12–17 are 09–17), so no time is offered
    twice and a lesson can run across the join."""
    merged: list[Interval] = []
    for start, end in sorted(intervals):
        if merged and start <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))
    return merged


def next_full_hour(moment: datetime) -> datetime:
    """The moment itself if it is exactly on the hour, otherwise the next full hour."""
    hour = moment.replace(minute=0, second=0, microsecond=0)
    return hour if hour == moment else hour + timedelta(hours=1)


class SlotFinder:
    def __init__(self, config: BookingSettings | None = None, now: datetime | None = None):
        self.config = config or BookingSettings.load()
        self.now = now or timezone.now()
        self.tz = self.config.zone
        self._open_hours = list(WeeklyAvailability.objects.all())

    # --- the booking window --------------------------------------------------
    @property
    def earliest(self) -> datetime:
        return self.now + timedelta(hours=self.config.notice_hours)

    @property
    def latest(self) -> datetime:
        last_day = timezone.localdate(self.now, self.tz) + timedelta(days=self.config.days_ahead)
        return self._at(last_day + timedelta(days=1), datetime.min.time())

    def _days(self):
        day, last = timezone.localdate(self.earliest, self.tz), timezone.localdate(self.latest, self.tz)
        while day <= last:
            yield day
            day += timedelta(days=1)

    # --- public API ----------------------------------------------------------
    def slots(self, minutes: int, exclude: Lesson | None = None, kind: str = Lesson.Kind.LESSON) -> list[datetime]:
        """Every bookable start time in the window, in order."""
        SeriesExtender(self.config, self.now).extend_all()
        busy, week_open = self._busy(exclude), self._week_open(kind, exclude)
        days = (self._day_slots(day, minutes, busy, kind) for day in self._days())
        return [start for starts in days for start in starts if week_open(start)]

    def is_bookable(self, start: datetime, minutes: int, exclude: Lesson | None = None,
                    kind: str = Lesson.Kind.LESSON) -> bool:
        day = timezone.localdate(start, self.tz)
        starts = self._day_slots(day, minutes, self._busy(exclude), kind)
        return start in starts and self._week_open(kind, exclude)(start)

    # --- building blocks -----------------------------------------------------
    def _at(self, day: date, time) -> datetime:
        return datetime.combine(day, time, tzinfo=self.tz)

    def _windows(self, day: date) -> list[Interval]:
        return merge_intervals([
            (self._at(day, block.start_time), self._at(day, block.end_time))
            for block in self._open_hours
            if block.weekday == day.weekday()
        ])

    def _day_slots(self, day: date, minutes: int, busy: list[Interval], kind: str) -> list[datetime]:
        length = timedelta(minutes=minutes)
        return [
            start for window in self._windows(day) for start in self._candidates(window, minutes, kind)
            if self._fits(start, start + length, busy)
        ]

    def _candidates(self, window: Interval, minutes: int, kind: str):
        if kind == Lesson.Kind.TRIAL and self.config.trial_times == BookingSettings.TrialTimes.END_OF_BLOCK:
            return end_of_block_starts(window, minutes)
        return self._on_the_hour(window, minutes)

    @staticmethod
    def _on_the_hour(window: Interval, minutes: int):
        """Start times on the hour (in the tutor's time zone) inside an open-hours window. Steps
        in real hours (UTC), so a night when the clocks change gives no hour twice or never."""
        tz, length = window[0].tzinfo, timedelta(minutes=minutes)
        start, end = next_full_hour(window[0]).astimezone(UTC), window[1].astimezone(UTC)
        while start + length <= end:
            yield start.astimezone(tz)
            start += timedelta(hours=1)

    def _week_open(self, kind: str, exclude: Lesson | None):
        """A check that a start time isn't in a week that already has the most trials allowed."""
        if kind != Lesson.Kind.TRIAL:
            return lambda start: True
        limit = WeeklyTrialLimit(self.config, self.now, exclude)
        full = limit.full_weeks()
        return lambda start: limit.week_of(start) not in full

    def _fits(self, start: datetime, end: datetime, busy: list[Interval]) -> bool:
        return start >= self.earliest and end <= self.latest and not overlaps(start, end, busy)

    def _busy(self, exclude: Lesson | None) -> list[Interval]:
        pad = timedelta(minutes=self.config.buffer_minutes)
        lessons = Lesson.objects.holding(self.now).overlapping(self.earliest - pad, self.latest + pad)
        if exclude is not None:
            lessons = lessons.exclude(pk=exclude.pk)
        taken = [(s - pad, e + pad) for s, e in lessons.values_list("start", "end")]
        off = TimeOff.objects.filter(start__lt=self.latest, end__gt=self.earliest).values_list("start", "end")
        return taken + list(off)
