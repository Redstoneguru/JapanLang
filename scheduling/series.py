"""Turn weekly lesson series into real lessons, a few weeks ahead.

Runs whenever free times are worked out or the tutor's calendar loads, so
regular students' times are always taken before anyone else can book them.
A week that clashes with an existing lesson or time off is skipped, and a week that was
created once (even if later moved or cancelled) is never created again.
"""

from datetime import date, datetime, timedelta

from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import BookingSettings, Lesson, LessonSeries, TimeOff

EXTRA_WEEKS = 2  # create a little beyond the booking window


class SeriesExtender:
    def __init__(self, config: BookingSettings, now: datetime | None = None):
        self.config = config
        self.now = now or timezone.now()

    @property
    def horizon(self) -> date:
        today = timezone.localdate(self.now, self.config.zone)
        return today + timedelta(days=self.config.days_ahead + 7 * EXTRA_WEEKS)

    def extend_all(self) -> int:
        return sum(self.extend(series) for series in LessonSeries.objects.filter(active=True))

    def extend(self, series: LessonSeries) -> int:
        """Create this series' missing lessons up to the horizon. Returns how many were made.

        Times are in the series' own time zone, so they stay put if the tutor's zone changes.
        A week is known by its date (`occurrence`), so a lesson moved to another day still counts.
        """
        made_before = set(series.lessons.values_list("occurrence", flat=True))
        missing = [day for day in self._dates(series) if day not in made_before]
        return sum(self._create(series, day) for day in missing)

    def skipped(self, series: LessonSeries) -> list[datetime]:
        """Weeks up to the horizon left out for a clash or time off (after `extend`), as start times."""
        made = set(series.lessons.values_list("occurrence", flat=True))
        starts = [week_start(series, day) for day in self._dates(series) if day not in made]
        return [start for start in starts if start > self.now]

    def _dates(self, series: LessonSeries):
        day = max(series.starts_on, timezone.localdate(self.now, series.zone))
        day += timedelta(days=(series.weekday - day.weekday()) % 7)
        last = min(series.ends_on or self.horizon, self.horizon)
        while day <= last:
            yield day
            day += timedelta(days=7)

    def _create(self, series: LessonSeries, day: date) -> int:
        """One week's lesson. The unique rule on (series, occurrence) stops a second copy
        when two requests extend the series at the same moment."""
        start = week_start(series, day)
        end = start + timedelta(minutes=self.config.lesson_minutes)
        if self._skip(start, end):
            return 0
        try:
            with transaction.atomic():
                Lesson.objects.create(start=start, end=end, student=series.student, series=series, occurrence=day,
                                      meeting_link=series.meeting_link or self.config.default_meeting_link)
        except IntegrityError:
            return 0
        return 1

    def _skip(self, start: datetime, end: datetime) -> bool:
        """Past, clashing with a lesson (or a trial someone is confirming), or in time off."""
        if start <= self.now:
            return True
        return (Lesson.objects.holding(self.now).overlapping(start, end).exists()
                or TimeOff.objects.filter(start__lt=end, end__gt=start).exists())


def week_start(series: LessonSeries, day: date) -> datetime:
    return datetime.combine(day, series.start_time, tzinfo=series.zone)


def weeks_not_yet_made(start: datetime, end: datetime, now: datetime) -> list[tuple[LessonSeries, datetime]]:
    """Weekly lessons that would fall between start and end but haven't been created yet, so
    they'll be skipped without a word (e.g. time off added months ahead). Lessons already
    created are ordinary clashes."""
    weeks, length = [], timedelta(minutes=BookingSettings.load().lesson_minutes)
    for series in LessonSeries.objects.filter(active=True).select_related("student"):
        made = set(series.lessons.values_list("occurrence", flat=True))
        starts = _series_starts(series, (start - length, end), now)
        weeks += [(series, at) for at in starts if at.date() not in made]
    return weeks


def _series_starts(series: LessonSeries, window: tuple[datetime, datetime], now: datetime):
    """The series' start times strictly inside the window, after now."""
    day = max(timezone.localdate(window[0], series.zone), series.starts_on)
    last = min(timezone.localdate(window[1], series.zone), series.ends_on or date.max)
    while day <= last:
        at = week_start(series, day)
        if day.weekday() == series.weekday and max(now, window[0]) < at < window[1]:
            yield at
        day += timedelta(days=1)


def stop_series(series: LessonSeries, now: datetime | None = None) -> list[Lesson]:
    """End a series today and cancel its future lessons. Returns the cancelled lessons."""
    now = now or timezone.now()
    series.active = False
    series.ends_on = timezone.localdate(now, series.zone)
    series.save(update_fields=["active", "ends_on"])
    future = list(series.lessons.scheduled().filter(start__gt=now).order_by("start"))
    Lesson.objects.filter(pk__in=[lesson.pk for lesson in future]).update(status=Lesson.Status.CANCELLED, cancelled_at=now)
    return future
