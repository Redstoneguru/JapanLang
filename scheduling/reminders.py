"""Emails sent on a timer (by the send_lesson_reminders job): the day-before reminder,
a one-hour reminder for free trials, and the follow-up after a trial."""

from datetime import datetime, timedelta

from django.db.models import Q

from .emails import LessonMailer
from .models import Lesson, Prospect

REMIND_WITHIN = timedelta(hours=24)
SOON_WITHIN = timedelta(hours=1)
FOLLOW_UP_AFTER = timedelta(hours=2)
FOLLOW_UP_UNTIL = timedelta(days=7)  # don't send follow-ups for old trials (e.g. on first deploy)
NO_FOLLOW_UP = [Prospect.Status.NO_SHOW, Prospect.Status.NOT_A_FIT, Prospect.Status.STUDENT]


def _upcoming(now: datetime, within: timedelta):
    return Lesson.objects.scheduled().filter(start__gt=now, start__lte=now + within).select_related("student", "prospect")


def day_before(now: datetime):
    """Lessons in the next 24 hours. A trial that's already less than an hour away gets the
    one-hour reminder instead, so it isn't sent two reminders at once."""
    too_close = Q(kind=Lesson.Kind.TRIAL, start__lte=now + SOON_WITHIN)
    return _upcoming(now, REMIND_WITHIN).filter(reminder_sent_at__isnull=True).exclude(too_close)


def hour_before(now: datetime):
    return _upcoming(now, SOON_WITHIN).filter(kind=Lesson.Kind.TRIAL, soon_reminder_sent_at__isnull=True)


def follow_ups(now: datetime):
    """Trials that ended 2 hours ago or more (within the last week), for prospects the tutor
    hasn't marked as a no-show, not a fit, or already a student."""
    ended = Q(end__lte=now - FOLLOW_UP_AFTER, end__gt=now - FOLLOW_UP_UNTIL)
    trials = Lesson.objects.scheduled().filter(ended, kind=Lesson.Kind.TRIAL, followup_sent_at__isnull=True)
    return trials.filter(prospect__student__isnull=True).exclude(prospect__status__in=NO_FOLLOW_UP)


JOBS = [  # (email, field that records it was sent, which lessons)
    ("reminder", "reminder_sent_at", day_before),
    ("soon", "soon_reminder_sent_at", hour_before),
    ("followup", "followup_sent_at", follow_ups),
]


def send_due(now: datetime) -> dict[str, int]:
    """Send every email that's due, once each. Returns how many of each were sent."""
    return {event: _send(event, sent_field, lessons(now), now) for event, sent_field, lessons in JOBS}


def _send(event: str, sent_field: str, lessons, now: datetime) -> int:
    lessons = list(lessons.select_related("student", "prospect"))
    for lesson in lessons:
        LessonMailer(lesson).send(event, notify_tutor=False)
    Lesson.objects.filter(pk__in=[lesson.pk for lesson in lessons]).update(**{sent_field: now})
    return len(lessons)
