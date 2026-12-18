"""Lessons, the tutor's open hours, and the rules for booking them.

Open hours (WeeklyAvailability) are clock times in the tutor's time zone
(BookingSettings.time_zone); lesson times are stored in UTC like every other
datetime in Django, so changing a time zone never moves a lesson. See zones.py.
"""

import uuid
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import Q

from .zones import default_zone, validate_zone, zone


def minutes_between(low: int, high: int) -> list:
    """A length in minutes: at least `low` (a 0-minute lesson can't be booked), at most `high`."""
    return [MinValueValidator(low), MaxValueValidator(high)]


# The reminder goes out this long before a lesson, while it can still be changed (24 hours' notice).
REMIND_BEFORE = timedelta(hours=48)
SOON_BEFORE = timedelta(hours=1)  # the "starts in about an hour" reminder


class BookingSettings(models.Model):
    """One row of booking rules for the whole site (see `load`)."""

    lesson_minutes = models.PositiveSmallIntegerField(
        default=60, validators=minutes_between(5, 480), help_text="Length of a regular lesson."
    )
    trial_minutes = models.PositiveSmallIntegerField(
        default=15, validators=minutes_between(5, 240), help_text="Length of a free trial lesson."
    )
    notice_hours = models.PositiveSmallIntegerField(
        default=24, validators=[MaxValueValidator(720)],
        help_text="Bookings, changes and cancellations need at least this much notice.",
    )
    days_ahead = models.PositiveSmallIntegerField(
        default=28, validators=[MinValueValidator(1), MaxValueValidator(180)], help_text="How far ahead people can book."
    )
    buffer_minutes = models.PositiveSmallIntegerField(
        default=0, validators=[MaxValueValidator(240)], help_text="Break kept free around each lesson."
    )
    default_meeting_link = models.URLField(blank=True, help_text="Used for new lessons, e.g. your Zoom or Meet room.")
    time_zone = models.CharField(
        max_length=64, default=default_zone, validators=[validate_zone],
        help_text="Your time zone. Your open hours and the times on your pages and emails use it. "
                  "Changing it never moves booked or weekly lessons.",
    )
    feed_token = models.UUIDField(default=uuid.uuid4, editable=False)

    class TrialTimes(models.TextChoices):
        ANY_HOUR = "any", "On any hour of your open hours"
        END_OF_BLOCK = "end", "Packed into the last hour of each open-hours block"

    trial_times = models.CharField(
        max_length=3, choices=TrialTimes.choices, default=TrialTimes.ANY_HOUR, db_default=TrialTimes.ANY_HOUR,
        help_text="Packing trials together keeps your other hours free for full lessons.",
    )
    max_trials_per_week = models.PositiveSmallIntegerField(
        default=0, db_default=0, help_text="Most free trials in one week (Monday to Sunday). 0 means no limit."
    )
    allow_repeat_trials = models.BooleanField(
        default=False, db_default=False,
        help_text="Let someone who has already had a free trial book another one with the same email.",
    )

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

    class Level(models.TextChoices):
        NONE = "none", "Complete beginner"
        KANA = "kana", "I know some hiragana or katakana"
        BEGINNER = "beginner", "Beginner (simple conversations)"
        INTERMEDIATE = "intermediate", "Intermediate"
        ADVANCED = "advanced", "Advanced"

    class Status(models.TextChoices):
        NEW = "new", "New"
        ATTENDED = "attended", "Attended"
        NO_SHOW = "no_show", "Didn't show up"
        STUDENT = "student", "Became a student"
        NOT_A_FIT = "not_a_fit", "Not a fit"

    name = models.CharField(max_length=120)
    email = models.EmailField()
    message = models.TextField(blank=True)
    level = models.CharField(max_length=12, choices=Level.choices, blank=True, db_default="")
    goals = models.TextField(blank=True, db_default="")
    preferred_times = models.CharField(max_length=200, blank=True, db_default="")
    heard_from = models.CharField(max_length=200, blank=True, db_default="")
    utm_source = models.CharField(max_length=100, blank=True, db_default="", help_text="The post or app nudge that sent them.")
    utm_medium = models.CharField(max_length=100, blank=True, db_default="")
    utm_campaign = models.CharField(max_length=100, blank=True, db_default="")
    time_zone = models.CharField(max_length=64, blank=True, help_text="From their browser when they booked.")
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.NEW, db_default=Status.NEW)
    notes = models.TextField(blank=True, db_default="", help_text="Private. Only you see this.")
    recap = models.TextField(
        blank=True, default="", db_default="", verbose_name="Recap for the follow-up email",
        help_text="Optional: a line or two about the trial (e.g. \"We worked on reading hiragana.\"). "
                  "It goes into the email sent 2 hours after the trial.",
    )
    followups_paused = models.BooleanField(
        default=False, db_default=False, verbose_name="Replied, pause follow-ups",
        help_text="Tick when they've replied, so the day-3 and day-10 emails don't go out.",
    )
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="prospect_records",
        help_text="Set once they become a student.",
    )
    account = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="trial_records",
        help_text="Their learner or student account, once we know it's theirs (accounts/identity.py). "
                  "Unlike `student`, set before they become a student, and kept if they change their email.",
    )
    signup_link_sent_at = models.DateTimeField(
        null=True, blank=True, help_text="When you emailed them a link to make their own account. Once they sign "
                                         "up and confirm their email, the account becomes a student account by itself.",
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

    def holding(self, now):
        """Lessons that take up their time: scheduled ones, and trials still waiting for
        their email confirmation (until the hold runs out)."""
        held = Q(status=Lesson.Status.PENDING, hold_until__gt=now)
        return self.filter(Q(status=Lesson.Status.SCHEDULED) | held)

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
        PENDING = "pending", "Waiting for email confirmation"

    start = models.DateTimeField(db_index=True)
    end = models.DateTimeField()
    kind = models.CharField(max_length=10, choices=Kind.choices, default=Kind.LESSON)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.SCHEDULED)
    student = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="lessons"
    )
    prospect = models.ForeignKey(Prospect, null=True, blank=True, on_delete=models.CASCADE, related_name="lessons")
    series = models.ForeignKey(LessonSeries, null=True, blank=True, on_delete=models.SET_NULL, related_name="lessons")
    occurrence = models.DateField(
        null=True, blank=True, help_text="For a weekly lesson: the week's date it was made for, kept if it is moved."
    )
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
    # Free trials: held for a short time until the prospect confirms their email.
    hold_until = models.DateTimeField(null=True, blank=True)
    soon_reminder_sent_at = models.DateTimeField(null=True, blank=True)
    followup_sent_at = models.DateTimeField(null=True, blank=True)
    followup2_sent_at = models.DateTimeField(null=True, blank=True, help_text="Day-3 follow-up after a trial.")
    followup3_sent_at = models.DateTimeField(null=True, blank=True, help_text="Day-10 follow-up after a trial.")
    noshow_sent_at = models.DateTimeField(null=True, blank=True, help_text="\"Sorry we missed each other\" email.")

    objects = LessonQuerySet.as_manager()

    class Meta:
        ordering = ["start"]
        constraints = [
            models.CheckConstraint(
                condition=Q(student__isnull=False) | Q(prospect__isnull=False), name="lesson_has_attendee"
            ),
            models.CheckConstraint(condition=Q(end__gt=models.F("start")), name="lesson_ends_after_start"),
            models.UniqueConstraint(
                fields=["series", "occurrence"], condition=Q(series__isnull=False, occurrence__isnull=False),
                name="one_lesson_per_series_week",
            ),
        ]

    def __str__(self):
        return f"{self.attendee_name} · {self.start:%Y-%m-%d %H:%M}"

    @property
    def attendee(self):
        """The student, or the prospect if this is a trial for someone without an account."""
        return self.student if self.student is not None else self.prospect

    @property
    def attendee_name(self):
        return self.attendee.name

    @property
    def attendee_email(self):
        return self.attendee.email

    @property
    def attendee_time_zone(self) -> str:
        """The student's or prospect's time zone, or "" if we don't know it yet."""
        return self.attendee.time_zone

    @property
    def duration(self) -> timedelta:
        return self.end - self.start

    def reset_reminders(self, now) -> None:
        """After a move. A new time already inside a reminder's window needs no reminder: the
        "moved" email has just given them every detail, so it counts as sent."""
        self.reminder_sent_at = now if self.start - now < REMIND_BEFORE else None
        self.soon_reminder_sent_at = now if self.start - now < SOON_BEFORE else None

    @property
    def is_scheduled(self):
        return self.status == self.Status.SCHEDULED

    @property
    def is_pending(self):
        return self.status == self.Status.PENDING
