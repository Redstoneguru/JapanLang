"""Work out which start times are free to book.

For each day in the booking window: take the tutor's open hours, remove time
off and existing lessons (plus the break around them), and offer every start
time on the hour where a whole lesson fits. Nothing before now + notice.
"""

from datetime import date, datetime, timedelta

from django.utils import timezone

from .models import BookingSettings, Lesson, TimeOff, WeeklyAvailability
from .series import SeriesExtender

Interval = tuple[datetime, datetime]


def overlaps(start: datetime, end: datetime, busy: list[Interval]) -> bool:
    return any(start < b_end and end > b_start for b_start, b_end in busy)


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
    def slots(self, minutes: int, exclude: Lesson | None = None) -> list[datetime]:
        """Every bookable start time in the window, in order."""
        SeriesExtender(self.config, self.now).extend_all()
        busy = self._busy(exclude)
        return [start for day in self._days() for start in self._day_slots(day, minutes, busy)]

    def is_bookable(self, start: datetime, minutes: int, exclude: Lesson | None = None) -> bool:
        day = timezone.localdate(start, self.tz)
        return start in self._day_slots(day, minutes, self._busy(exclude))

    # --- building blocks -----------------------------------------------------
    def _at(self, day: date, time) -> datetime:
        return datetime.combine(day, time, tzinfo=self.tz)

    def _windows(self, day: date) -> list[Interval]:
        return [
            (self._at(day, block.start_time), self._at(day, block.end_time))
            for block in self._open_hours
            if block.weekday == day.weekday()
        ]

    def _day_slots(self, day: date, minutes: int, busy: list[Interval]) -> list[datetime]:
        return [start for window in self._windows(day) for start in self._starts(window, minutes, busy)]

    def _starts(self, window: Interval, minutes: int, busy: list[Interval]):
        """Start times on the hour (in the tutor's time zone) inside an open-hours window."""
        length, start = timedelta(minutes=minutes), next_full_hour(window[0])
        while start + length <= window[1]:
            if self._fits(start, start + length, busy):
                yield start
            start += timedelta(hours=1)

    def _fits(self, start: datetime, end: datetime, busy: list[Interval]) -> bool:
        return start >= self.earliest and end <= self.latest and not overlaps(start, end, busy)

    def _busy(self, exclude: Lesson | None) -> list[Interval]:
        pad = timedelta(minutes=self.config.buffer_minutes)
        lessons = Lesson.objects.scheduled().overlapping(self.earliest - pad, self.latest + pad)
        if exclude is not None:
            lessons = lessons.exclude(pk=exclude.pk)
        taken = [(s - pad, e + pad) for s, e in lessons.values_list("start", "end")]
        off = TimeOff.objects.filter(start__lt=self.latest, end__gt=self.earliest).values_list("start", "end")
        return taken + list(off)
