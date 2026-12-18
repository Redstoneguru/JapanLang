"""Emails sent on a timer (by the send_lesson_reminders job): a reminder about 48 hours
before each lesson (while it can still be changed), a one-hour reminder, and the emails after a trial.

After a trial: a follow-up 2 hours after the tutor marks it attended (or a day after it,
if they never mark it, so a no-show marked late isn't thanked for coming), then on day 3 and day 10, each with the prices
and a link to pick a first lesson. They stop as soon as the prospect is still deciding no
longer: they became a student, were marked a no-show or not a fit, booked a lesson or
another trial, or the tutor ticked "Replied, pause follow-ups". Someone marked as a
no-show gets one "sorry we missed each other" email instead.
"""

from datetime import datetime, timedelta

from django.db.models import Exists, F, OuterRef, Q

from accounts.models import User

from .emails import LessonMailer
from .models import REMIND_BEFORE, SOON_BEFORE, Lesson, Prospect

SOON_WITHIN = SOON_BEFORE
FOLLOW_UP_AFTER = timedelta(hours=2)
UNMARKED_AFTER = timedelta(days=1)  # the tutor hasn't said whether they came
SECOND_AFTER, THIRD_AFTER = timedelta(days=3), timedelta(days=10)
SEND_WITHIN = timedelta(days=7)  # skip an email that's over a week late (e.g. old trials on first deploy)
NO_FOLLOW_UP = [Prospect.Status.NO_SHOW, Prospect.Status.NOT_A_FIT, Prospect.Status.STUDENT]


def _upcoming(now: datetime, within: timedelta):
    return Lesson.objects.scheduled().filter(start__gt=now, start__lte=now + within).select_related("student", "prospect")


def two_days_before(now: datetime):
    """Lessons in the next 48 hours that were booked before then. One booked inside the window
    needs no reminder (its booking email is fresh), and one under an hour away gets the
    one-hour reminder instead, so it isn't sent two at once."""
    booked_inside_window = Q(created_at__gt=F("start") - REMIND_BEFORE)
    too_close = Q(start__lte=now + SOON_WITHIN)
    due = _upcoming(now, REMIND_BEFORE).filter(reminder_sent_at__isnull=True)
    return due.exclude(booked_inside_window).exclude(too_close)


def hour_before(now: datetime):
    """Every lesson, trial or not, about an hour before it starts. Not one booked less than
    an hour ahead: its booking email has just given every detail."""
    booked_inside_hour = Q(created_at__gt=F("start") - SOON_WITHIN)
    return _upcoming(now, SOON_WITHIN).filter(soon_reminder_sent_at__isnull=True).exclude(booked_inside_hour)


# ---------- after a trial ----------
def _trials_ended(now: datetime, after: timedelta):
    """Trials that ended at least `after` ago, but not more than a week past that."""
    ended = Q(end__lte=now - after, end__gt=now - after - SEND_WITHIN)
    return Lesson.objects.scheduled().filter(ended, kind=Lesson.Kind.TRIAL)


def _moved_on():
    """Conditions under which a trial's prospect has stopped deciding: they booked a lesson
    (even one that's already over), booked another trial, or have a student account."""
    booked_lesson = Lesson.objects.scheduled().filter(prospect=OuterRef("prospect"), kind=Lesson.Kind.LESSON)
    later_trial = Lesson.objects.filter(prospect=OuterRef("prospect"), kind=Lesson.Kind.TRIAL, start__gt=OuterRef("start"))
    student = User.objects.filter(role=User.Role.STUDENT, email__iexact=OuterRef("prospect__email"))
    return Exists(booked_lesson) | Exists(later_trial.exclude(status=Lesson.Status.CANCELLED)) | Exists(student)


def still_deciding(trials):
    deciding = trials.filter(prospect__student__isnull=True, prospect__followups_paused=False)
    return deciding.exclude(prospect__status__in=NO_FOLLOW_UP).exclude(_moved_on())


def follow_ups(now: datetime):
    """The first follow-up: soon after a trial marked attended, a day after one left unmarked."""
    attended = _trials_ended(now, FOLLOW_UP_AFTER).filter(prospect__status=Prospect.Status.ATTENDED)
    unmarked = _trials_ended(now, UNMARKED_AFTER).filter(prospect__status=Prospect.Status.NEW)
    return still_deciding((attended | unmarked).filter(followup_sent_at__isnull=True))


def second_follow_ups(now: datetime):
    due = _trials_ended(now, SECOND_AFTER).filter(followup_sent_at__isnull=False, followup2_sent_at__isnull=True)
    return still_deciding(due)


def third_follow_ups(now: datetime):
    due = _trials_ended(now, THIRD_AFTER).filter(followup2_sent_at__isnull=False, followup3_sent_at__isnull=True)
    return still_deciding(due)


def no_shows(now: datetime):
    """Trials the tutor marked as missed (it may be hours after the trial), once each."""
    missed = _trials_ended(now, FOLLOW_UP_AFTER).filter(prospect__status=Prospect.Status.NO_SHOW)
    return missed.filter(noshow_sent_at__isnull=True).exclude(_moved_on())


JOBS = [  # (email, field that records it was sent, which lessons)
    ("reminder", "reminder_sent_at", two_days_before),
    ("soon", "soon_reminder_sent_at", hour_before),
    ("followup", "followup_sent_at", follow_ups),
    ("followup-2", "followup2_sent_at", second_follow_ups),
    ("followup-3", "followup3_sent_at", third_follow_ups),
    ("noshow", "noshow_sent_at", no_shows),
]


def send_due(now: datetime) -> dict[str, int]:
    """Send every email that's due, once each. Returns how many of each were sent."""
    return {event: _send(event, sent_field, lessons(now), now) for event, sent_field, lessons in JOBS}


def _send(event: str, sent_field: str, lessons, now: datetime) -> int:
    """Each lesson is marked as sent straight after its own email goes, so one that failed
    (e.g. the mail service was down) is tried again next run, and a crash midway never
    sends the earlier ones twice."""
    sent = 0
    for lesson in lessons.select_related("student", "prospect"):
        if LessonMailer(lesson, now).send(event, notify_tutor=False):
            Lesson.objects.filter(pk=lesson.pk).update(**{sent_field: now})
            sent += 1
    return sent
