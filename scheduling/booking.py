"""Booking, changing and cancelling lessons.

Every change that takes a time slot runs inside `booking_lock()`: it locks the
single BookingSettings row, so two people grabbing the same time are handled
one after the other and the second is told the time was just taken.
"""

from contextlib import contextmanager
from datetime import datetime, timedelta

from django.db import transaction
from django.utils import timezone

from .availability import SlotFinder
from .models import BookingSettings, Lesson, Prospect


class BookingError(Exception):
    """A booking rule was broken. The message is safe to show to the person booking."""


@contextmanager
def booking_lock():
    pk = BookingSettings.load().pk
    with transaction.atomic():
        yield BookingSettings.objects.select_for_update().get(pk=pk)


class BookingService:
    def __init__(self, now: datetime | None = None):
        self.now = now or timezone.now()

    # --- rules ---------------------------------------------------------------
    def can_change(self, lesson: Lesson, config: BookingSettings | None = None) -> bool:
        """Students and prospects can change or cancel until the notice period starts."""
        config = config or BookingSettings.load()
        return lesson.is_scheduled and lesson.start - self.now >= timedelta(hours=config.notice_hours)

    def _require_free(self, config, start, kind, exclude=None) -> datetime:
        minutes = config.minutes_for(kind)
        if not SlotFinder(config, self.now).is_bookable(start, minutes, exclude):
            raise BookingError("Sorry, that time isn't available any more. Please pick another one.")
        return start + timedelta(minutes=minutes)

    def _require_changeable(self, config, lesson):
        if not self.can_change(lesson, config):
            hours = config.notice_hours
            raise BookingError(f"Lessons can only be changed or cancelled at least {hours} hours ahead.")

    # --- students ------------------------------------------------------------
    def book_for_student(self, student, start: datetime) -> Lesson:
        with booking_lock() as config:
            end = self._require_free(config, start, Lesson.Kind.LESSON)
            return Lesson.objects.create(
                start=start, end=end, student=student, booked_by=student,
                meeting_link=config.default_meeting_link,
            )

    def reschedule(self, lesson: Lesson, start: datetime) -> Lesson:
        """Move a lesson to a new free time (student or prospect asking)."""
        with booking_lock() as config:
            self._require_changeable(config, lesson)
            lesson.end = self._require_free(config, start, lesson.kind, exclude=lesson)
            lesson.start = start
            lesson.reminder_sent_at = None
            lesson.save(update_fields=["start", "end", "reminder_sent_at"])
            return lesson

    def cancel(self, lesson: Lesson, by_tutor: bool = False) -> Lesson:
        with booking_lock() as config:
            if not by_tutor:
                self._require_changeable(config, lesson)
            lesson.status, lesson.cancelled_at = Lesson.Status.CANCELLED, self.now
            lesson.save(update_fields=["status", "cancelled_at"])
            return lesson

    # --- prospects -----------------------------------------------------------
    def book_trial(self, name: str, email: str, message: str, start: datetime, time_zone: str = "") -> Lesson:
        with booking_lock() as config:
            self._require_no_other_trial(email)
            end = self._require_free(config, start, Lesson.Kind.TRIAL)
            prospect = Prospect.objects.create(name=name, email=email, message=message, time_zone=time_zone)
            return Lesson.objects.create(
                start=start, end=end, kind=Lesson.Kind.TRIAL, prospect=prospect,
                meeting_link=config.default_meeting_link,
            )

    def _require_no_other_trial(self, email: str):
        taken = Lesson.objects.upcoming(self.now).filter(kind=Lesson.Kind.TRIAL, prospect__email__iexact=email)
        if taken.exists():
            raise BookingError(
                "You already have a free trial booked. Use the link in your confirmation email to change it."
            )

    # --- tutor ---------------------------------------------------------------
    def tutor_save(self, lesson: Lesson) -> Lesson:
        """The tutor can book outside open hours and at short notice, but never on top of another lesson."""
        with booking_lock():
            clash = Lesson.objects.scheduled().overlapping(lesson.start, lesson.end).exclude(pk=lesson.pk)
            if lesson.is_scheduled and clash.exists():
                raise BookingError(f"That clashes with {clash.first().attendee_name}'s lesson.")
            lesson.save()
            return lesson

    def tutor_move(self, lesson: Lesson, start: datetime) -> Lesson:
        lesson.end = start + lesson.duration
        lesson.start = start
        lesson.reminder_sent_at = None
        return self.tutor_save(lesson)
