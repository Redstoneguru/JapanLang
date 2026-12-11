"""Lessons, the tutor's open hours, and the rules for booking them.

Open hours (WeeklyAvailability) are clock times in the tutor's time zone
(BookingSettings.time_zone); lesson times are stored in UTC like every other
datetime in Django, so changing a time zone never moves a lesson. See zones.py.
"""

import uuid
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q

from .zones import default_zone, validate_zone, zone


class BookingSettings(models.Model):
    """One row of booking rules for the whole site (see `load`)."""

    lesson_minutes = models.PositiveSmallIntegerField(default=60, help_text="Length of a regular lesson.")
    trial_minutes = models.PositiveSmallIntegerField(default=15, help_text="Length of a free trial lesson.")
    notice_hours = models.PositiveSmallIntegerField(
        default=24, help_text="Bookings, changes and cancellations need at least this much notice."
    )
    days_ahead = models.PositiveSmallIntegerField(default=28, help_text="How far ahead people can book.")
    buffer_minutes = models.PositiveSmallIntegerField(default=0, help_text="Break kept free around each lesson.")
    default_meeting_link = models.URLField(blank=True, help_text="Used for new lessons, e.g. your Zoom or Meet room.")
    time_zone = models.CharField(
        max_length=64, default=default_zone, validators=[validate_zone],
        help_text="Your time zone. Your open hours and the times on your pages and emails use it. "
                  "Changing it never moves booked or weekly lessons.",
    )
    feed_token = models.UUIDField(default=uuid.uuid4, editable=False)

    class Meta:
        verbose_name_plural = "booking settings"

    def __str__(self):
        return "Booking settings"

    @classmethod
    def load(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj

    @property
    def zone(self):
        return zone(self.time_zone)

    def minutes_for(self, kind):
        return self.trial_minutes if kind == Lesson.Kind.TRIAL else self.lesson_minutes


class WeekdayChoices(models.IntegerChoices):
    MONDAY = 0, "Monday"
    TUESDAY = 1, "Tuesday"
    WEDNESDAY = 2, "Wednesday"
    THURSDAY = 3, "Thursday"
    FRIDAY = 4, "Friday"
    SATURDAY = 5, "Saturday"
    SUNDAY = 6, "Sunday"


def validate_time_range(start, end):
    if start is not None and end is not None and end <= start:
        raise ValidationError("The end must be after the start.")


class WeeklyAvailability(models.Model):
    """A block of open hours that repeats every week, e.g. Monday 16:00–20:00."""

    weekday = models.PositiveSmallIntegerField(choices=WeekdayChoices.choices)
    start_time = models.TimeField()
    end_time = models.TimeField()

    class Meta:
        ordering = ["weekday", "start_time"]
        verbose_name_plural = "weekly availability"

    def __str__(self):
        return f"{self.get_weekday_display()} {self.start_time:%H:%M}–{self.end_time:%H:%M}"

    def clean(self):
        validate_time_range(self.start_time, self.end_time)


class TimeOff(models.Model):
    """A period when nobody can book, even inside open hours (holidays, appointments)."""

    start = models.DateTimeField()
    end = models.DateTimeField()
    reason = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["start"]
        verbose_name_plural = "time off"

    def __str__(self):
        return self.reason or "Time off"

    def clean(self):
        validate_time_range(self.start, self.end)


class Prospect(models.Model):
    """Someone without an account who booked a free trial."""

    name = models.CharField(max_length=120)
    email = models.EmailField()
    message = models.TextField(blank=True)
    time_zone = models.CharField(max_length=64, blank=True, help_text="From their browser when they booked.")
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="prospect_records",
        help_text="Set once they become a student.",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.name} <{self.email}>"


class LessonSeries(models.Model):
    """A regular weekly lesson, e.g. Aiko every Tuesday at 17:00. Creates lessons ahead of time."""

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="lesson_series")
    weekday = models.PositiveSmallIntegerField(choices=WeekdayChoices.choices)
    start_time = models.TimeField()
    starts_on = models.DateField()
    ends_on = models.DateField(null=True, blank=True)
    meeting_link = models.URLField(blank=True)
    time_zone = models.CharField(
        max_length=64, blank=True, help_text="The tutor's time zone when this was set up; its lessons stay in it."
    )
    active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["weekday", "start_time"]
        verbose_name_plural = "lesson series"

    def __str__(self):
        return f"{self.student} · {self.get_weekday_display()}s {self.start_time:%H:%M}"

    def save(self, *args, **kwargs):
        if not self.time_zone:  # pin to the tutor's zone at the time it's set up
            self.time_zone = BookingSettings.load().time_zone
        super().save(*args, **kwargs)

    @property
    def zone(self):
        return zone(self.time_zone)


class LessonQuerySet(models.QuerySet):
    def scheduled(self):
        return self.filter(status=Lesson.Status.SCHEDULED)

    def upcoming(self, now):
        return self.scheduled().filter(end__gt=now).order_by("start")

    def overlapping(self, start, end):
        return self.filter(start__lt=end, end__gt=start)

    def for_user(self, user):
        return self.filter(student=user)


class Lesson(models.Model):
    class Kind(models.TextChoices):
        LESSON = "lesson", "Lesson"
        TRIAL = "trial", "Free trial"

    class Status(models.TextChoices):
        SCHEDULED = "scheduled", "Scheduled"
        CANCELLED = "cancelled", "Cancelled"

    start = models.DateTimeField(db_index=True)
    end = models.DateTimeField()
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.LESSON)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.SCHEDULED)
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="lessons"
    )
    prospect = models.ForeignKey(Prospect, null=True, blank=True, on_delete=models.CASCADE, related_name="lessons")
    series = models.ForeignKey(LessonSeries, null=True, blank=True, on_delete=models.SET_NULL, related_name="lessons")
    meeting_link = models.URLField(blank=True)
    tutor_notes = models.TextField(blank=True, help_text="Private. Students never see this.")
    document = models.ForeignKey(
        "documents.Document", null=True, blank=True, on_delete=models.SET_NULL, related_name="lessons"
    )
    # Lets prospects (who have no login) see, change or cancel their trial from the link in their email.
    manage_token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    booked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    cancelled_at = models.DateTimeField(null=True, blank=True)
    reminder_sent_at = models.DateTimeField(null=True, blank=True)

    objects = LessonQuerySet.as_manager()

    class Meta:
        ordering = ["start"]
        constraints = [
            models.CheckConstraint(
                condition=Q(student__isnull=False) | Q(prospect__isnull=False), name="lesson_has_attendee"
            ),
            models.CheckConstraint(condition=Q(end__gt=models.F("start")), name="lesson_ends_after_start"),
        ]

    def __str__(self):
        return f"{self.attendee_name} · {self.start:%Y-%m-%d %H:%M}"

    @property
    def attendee_name(self):
        return self.student.name if self.student_id else self.prospect.name

    @property
    def attendee_email(self):
        return self.student.email if self.student_id else self.prospect.email

    @property
    def attendee_time_zone(self) -> str:
        """The student's or prospect's time zone, or "" if we don't know it yet."""
        return (self.student or self.prospect).time_zone

    @property
    def duration(self) -> timedelta:
        return self.end - self.start

    @property
    def is_scheduled(self):
        return self.status == self.Status.SCHEDULED
