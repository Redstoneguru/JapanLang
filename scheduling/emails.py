"""Emails about lessons: booked, changed, cancelled, and the day-before reminder.

Sent with Django's email settings (SMTP in production, see .env.example).
When email isn't set up they're printed to the server log instead.
Failures are logged, never shown to the person booking: the booking itself
already succeeded.
"""

import logging

from django.conf import settings
from django.core.mail import EmailMessage
from django.template.loader import render_to_string
from django.urls import reverse
from accounts.models import User

from .feed import single_lesson, site_url
from .models import BookingSettings, Lesson
from .zones import in_zone, their_time, zone

logger = logging.getLogger(__name__)

SUBJECTS = {
    "booked": "Your Japanese lesson is booked",
    "changed": "Your Japanese lesson has moved",
    "cancelled": "Your Japanese lesson is cancelled",
    "reminder": "Reminder: Japanese lesson tomorrow",
}


def manage_url(lesson: Lesson) -> str:
    if lesson.student_id:
        return site_url(reverse("my_lessons"))
    return site_url(reverse("trial_manage", args=[lesson.manage_token]))


def tutor_emails() -> list[str]:
    tutors = User.objects.filter(is_active=True).exclude(email="")
    return [u.email for u in tutors if u.is_tutor]


class LessonMailer:
    def __init__(self, lesson: Lesson):
        self.lesson = lesson

    def context(self, event: str, zone_name: str) -> dict:
        """Times written out in the given zone (the reader's)."""
        return {
            "lesson": self.lesson, "event": event, "tz": zone(zone_name).key,
            "start": in_zone(self.lesson.start, zone_name), "end": in_zone(self.lesson.end, zone_name),
            "manage_url": manage_url(self.lesson), "calendar_url": site_url(reverse("tutor_calendar")),
        }

    def attendee_zone(self) -> str:
        return self.lesson.attendee_time_zone or self.tutor_zone

    @property
    def tutor_zone(self) -> str:
        return BookingSettings.load().time_zone

    def their_time(self) -> dict:
        theirs = self.lesson.attendee_time_zone
        return {"their_start": their_time(self.lesson.start, theirs, self.tutor_zone), "their_tz": theirs}

    def send(self, event: str, notify_tutor: bool = True):
        self._safe(self._to_attendee, event)
        if notify_tutor:
            self._safe(self._to_tutor, event)

    def _safe(self, fn, event):
        try:
            fn(event)
        except Exception:  # never break a booking because email failed
            logger.exception("Couldn't send %s email for lesson %s", event, self.lesson.pk)

    def _to_attendee(self, event: str):
        if not self.lesson.attendee_email:
            return
        body = render_to_string("scheduling/emails/attendee.txt", self.context(event, self.attendee_zone()))
        msg = EmailMessage(SUBJECTS[event], body, settings.DEFAULT_FROM_EMAIL, [self.lesson.attendee_email])
        if event != "cancelled":
            msg.attach("lesson.ics", single_lesson(self.lesson), "text/calendar")
        msg.send()

    def _to_tutor(self, event: str):
        recipients = tutor_emails()
        if recipients and event != "reminder":
            context = self.context(event, self.tutor_zone)
            subject = f"Lesson {event}: {self.lesson.attendee_name}, {context['start']:%a %d %b %H:%M}"
            body = render_to_string("scheduling/emails/tutor.txt", {**context, **self.their_time()})
            EmailMessage(subject, body, settings.DEFAULT_FROM_EMAIL, recipients).send()
