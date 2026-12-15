"""Turn weekly lesson series into real lessons, a few weeks ahead.

Runs whenever free times are worked out or the tutor's calendar loads, so
regular students' times are always taken before anyone else can book them.
A week that clashes with an existing lesson or time off is skipped, and a week that was
created once (even if later cancelled) is never created again.
"""

from datetime import date, datetime, timedelta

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
        """
        made = 0
        for day in self._dates(series):
            made += self._create(series, datetime.combine(day, series.start_time, tzinfo=series.zone))
        return made

    def _dates(self, series: LessonSeries):
        day = max(series.starts_on, timezone.localdate(self.now, series.zone))
        day += timedelta(days=(series.weekday - day.weekday()) % 7)
        last = min(series.ends_on or self.horizon, self.horizon)
        while day <= last:
            yield day
            day += timedelta(days=7)

    def _create(self, series: LessonSeries, start: datetime) -> int:
        end = start + timedelta(minutes=self.config.lesson_minutes)
        if self._skip(series, start, end):
            return 0
        Lesson.objects.create(
            start=start, end=end, student=series.student, series=series,
            meeting_link=series.meeting_link or self.config.default_meeting_link,
        )
        return 1

    def _skip(self, series: LessonSeries, start: datetime, end: datetime) -> bool:
        """Past, made before (even if cancelled since), clashing with a lesson, or in time off."""
        if start <= self.now or series.lessons.filter(start=start).exists():
            return True
        return (Lesson.objects.scheduled().overlapping(start, end).exists()
                or TimeOff.objects.filter(start__lt=end, end__gt=start).exists())


def stop_series(series: LessonSeries, now: datetime | None = None) -> list[Lesson]:
    """End a series today and cancel its future lessons. Returns the cancelled lessons."""
    now = now or timezone.now()
    series.active = False
    series.ends_on = timezone.localdate(now, series.zone)
    series.save(update_fields=["active", "ends_on"])
    future = list(series.lessons.scheduled().filter(start__gt=now).order_by("start"))
    Lesson.objects.filter(pk__in=[lesson.pk for lesson in future]).update(status=Lesson.Status.CANCELLED, cancelled_at=now)
    return future
