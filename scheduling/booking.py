"""Booking, changing and cancelling lessons.

Every change that takes a time slot runs inside `booking_lock()`: it locks the
single BookingSettings row, so two people grabbing the same time are handled
one after the other and the second is told the time was just taken.
"""

import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta

from django.db import transaction
from django.utils import timezone

from .availability import SlotFinder
from .email_keys import reaches_same_inbox
from .models import BookingSettings, Lesson, Prospect
from .prospects import discard_lesson, merge_with_earlier
from .trials import HOLD, TrialNotAllowed, check_email_may_book


class BookingError(Exception):
    """A booking rule was broken. The message is safe to show to the person booking."""


SAME_TIME = "That's already when it is. Pick a different time to move it."


def too_soon(hours: int) -> str:
    return f"That time is now less than {hours} hour{'s' if hours != 1 else ''} away, so it can't be booked. Please pick a later one."


def clash_message(clash: Lesson) -> str:
    if clash.is_pending:  # held for someone confirming their email; it frees up if they don't
        return f"That clashes with {clash.attendee_name}'s trial, which is waiting for them to confirm their email."
    return f"That clashes with {clash.attendee_name}'s lesson."


def _require_new_time(lesson: Lesson, start: datetime) -> None:
    """Moving to the time it already has would only send a "has moved" email for nothing."""
    if start == lesson.start:
        raise BookingError(SAME_TIME)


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

    def _require_free(self, config, start, kind, exclude=None, as_of=None) -> datetime:
        """`as_of`: judge the notice period at that moment (when a held trial was booked)."""
        minutes, as_of = config.minutes_for(kind), as_of or self.now
        if start < as_of + timedelta(hours=config.notice_hours):
            raise BookingError(too_soon(config.notice_hours))
        if not SlotFinder(config, as_of).is_bookable(start, minutes, exclude, kind):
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
            _require_new_time(lesson, start)
            lesson.end = self._require_free(config, start, lesson.kind, exclude=lesson)
            lesson.start = start
            lesson.reset_reminders(self.now)
            lesson.save(update_fields=["start", "end", "reminder_sent_at", "soon_reminder_sent_at"])
            return lesson

    def cancel(self, lesson: Lesson, by_tutor: bool = False) -> Lesson:
        """Cancel a lesson. A trial nobody confirmed yet is simply removed: the tutor never saw it."""
        with booking_lock() as config:
            if lesson.is_pending:
                discard_lesson(lesson)
                return lesson
            if not by_tutor:
                self._require_changeable(config, lesson)
            lesson.status, lesson.cancelled_at = Lesson.Status.CANCELLED, self.now
            lesson.save(update_fields=["status", "cancelled_at"])
            return lesson

    # --- prospects -----------------------------------------------------------
    def book_trial(self, start: datetime, details: dict) -> Lesson:
        """Hold a trial time until the prospect confirms their email. `details` are Prospect
        fields (name, email, level, heard_from, time_zone, and `account` when booked from one).
        A stranger's email isn't checked here: if it can't have a trial, the confirmation email
        says why instead (trials.refusal_for), so the page reveals nothing about the address."""
        with booking_lock() as config:
            if details.get("account"):  # signed in: it's about their own account, so say it here
                self._require_email_may_book(config, details["email"], details["account"])
            end = self._require_free(config, start, Lesson.Kind.TRIAL)
            return Lesson.objects.create(
                start=start, end=end, kind=Lesson.Kind.TRIAL, prospect=Prospect.objects.create(**details),
                meeting_link=config.default_meeting_link, status=Lesson.Status.PENDING, hold_until=self.now + HOLD,
            )

    def confirm_trial(self, lesson: Lesson) -> Lesson:
        """The prospect clicked the link in their email. If the hold ran out meanwhile, the
        time is theirs as long as nobody else took it."""
        with booking_lock() as config:
            if lesson.is_scheduled:
                return lesson
            if not lesson.is_pending:
                raise BookingError("This booking was cancelled. Please book a new time.")
            self._require_email_may_book(config, lesson.prospect.email, lesson.prospect.account, exclude=lesson)
            if lesson.hold_until <= self.now:
                self._recheck_expired_hold(config, lesson)
            else:  # the weekly cap counts confirmed trials, so it may have filled up meanwhile
                booked_at = lesson.hold_until - HOLD  # a held time doesn't fall out of the notice period
                self._require_free(config, lesson.start, Lesson.Kind.TRIAL, exclude=lesson, as_of=booked_at)
            return self._schedule(lesson)

    def change_trial_email(self, lesson: Lesson, email: str) -> Lesson:
        """A mistyped address: keep the time, move the booking to the new address and hold it
        afresh. It gets a new private link, so the email sent to the wrong address stops working."""
        with booking_lock() as config:
            if not lesson.is_pending:
                raise BookingError("This booking is already confirmed or cancelled.")
            self._require_free(config, lesson.start, Lesson.Kind.TRIAL, exclude=lesson)
            return self._rehold(lesson, email)

    def _rehold(self, lesson, email):
        """The booking keeps its account only if the new address still reaches the account's inbox."""
        prospect = lesson.prospect
        if prospect.account and not reaches_same_inbox(prospect.account.email, email):
            prospect.account = None
        prospect.email = email
        prospect.save(update_fields=["email", "account"])
        lesson.manage_token, lesson.hold_until = uuid.uuid4(), self.now + HOLD
        lesson.save(update_fields=["manage_token", "hold_until"])
        return lesson

    def _recheck_expired_hold(self, config, lesson):
        self._require_free(config, lesson.start, Lesson.Kind.TRIAL, exclude=lesson)

    def _schedule(self, lesson):
        lesson.status, lesson.hold_until = Lesson.Status.SCHEDULED, None
        lesson.save(update_fields=["status", "hold_until"])
        lesson.prospect = merge_with_earlier(lesson.prospect)
        return lesson

    def book_first_lesson(self, trial: Lesson, start: datetime) -> Lesson:
        """After a free trial, the prospect picks their first regular lesson themselves (from
        the private link in their follow-up emails). One at a time: they can move it instead."""
        with booking_lock() as config:
            if Lesson.objects.upcoming(self.now).filter(prospect=trial.prospect, kind=Lesson.Kind.LESSON).exists():
                raise BookingError("You already have a lesson booked. You can move it to another time below.")
            end = self._require_free(config, start, Lesson.Kind.LESSON)
            return Lesson.objects.create(
                start=start, end=end, kind=Lesson.Kind.LESSON, prospect=trial.prospect,
                meeting_link=config.default_meeting_link,
            )

    def _require_email_may_book(self, config, email: str, account=None, exclude=None):
        try:
            check_email_may_book(config, email, self.now, account, exclude)
        except TrialNotAllowed as e:
            raise BookingError(str(e)) from e

    # --- tutor ---------------------------------------------------------------
    def tutor_save(self, lesson: Lesson) -> Lesson:
        """The tutor can book outside open hours and at short notice, but never on top of another
        lesson or a trial someone is still confirming."""
        with booking_lock():
            clash = Lesson.objects.holding(self.now).overlapping(lesson.start, lesson.end).exclude(pk=lesson.pk).first()
            if lesson.is_scheduled and clash:
                raise BookingError(clash_message(clash))
            lesson.save()
            return lesson

    def tutor_move(self, lesson: Lesson, start: datetime) -> Lesson:
        lesson.end = start + lesson.duration
        lesson.start = start
        lesson.reset_reminders(self.now)
        return self.tutor_save(lesson)
