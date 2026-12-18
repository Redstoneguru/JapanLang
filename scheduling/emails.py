"""Emails about lessons: booked, changed, cancelled, and the day-before reminder.

Sent with Django's email settings (Postmark or SMTP in production, see .env.example),
each tagged with its event so Postmark's stats show them separately.
When email isn't set up they're printed to the server log instead.
Failures are logged, never shown to the person booking: the booking itself
already succeeded.
"""

import logging
from datetime import datetime, timedelta

from django.conf import settings
from django.core.mail import EmailMessage
from django.urls import reverse
from django.utils import timezone
from accounts.models import User
from config.branded_email import BrandedEmail
from config.mail import tagged

from .booking import BookingService
from .feed import single_lesson, site_url
from .followups import FOLLOWUP_EVENTS, first_lesson_url, offer_context, trial_of
from .models import BookingSettings, Lesson
from .trials import STUDENT_EMAIL, confirm_url, refusal_for
from .zones import in_zone, their_time, zone

logger = logging.getLogger(__name__)

SUBJECTS = {
    "confirm": "Please confirm your free trial lesson",
    "refused": "About your free trial booking",
    "booked": "Your {what} is booked",
    "changed": "Your {what} has moved",
    "updated": "Your {what} details have changed",
    "cancelled": "Your {what} is cancelled",
    "reminder": "Reminder: your {what} is coming up",
    "soon": "Your {what} starts in about an hour",
    "followup": "Thanks for your trial lesson",
    "followup-2": "Ready for your first lesson?",
    "followup-3": "One last note about lessons",
    "noshow": "Let's find another time for your free trial",
}
TUTOR_EVENTS = {"booked", "changed", "cancelled"}
TEMPLATES = {  # others: attendee.txt
    "confirm": "trial_confirm.txt", "refused": "trial_refused.txt", "followup": "trial_followup.txt", "followup-2": "trial_followup_2.txt",
    "followup-3": "trial_followup_3.txt", "noshow": "trial_noshow.txt",
}
NO_CALENDAR_FILE = {"confirm", "refused"} | FOLLOWUP_EVENTS  # not booked (yet)


def manage_url(lesson: Lesson) -> str:
    """Students manage lessons from their account. A prospect's first lesson is on the
    first-lesson page of their trial; a trial has its own page."""
    if lesson.student is not None:
        return site_url(reverse("my_lessons"))
    trial = trial_of(lesson.prospect) if lesson.kind == Lesson.Kind.LESSON else None
    return first_lesson_url(trial) if trial else site_url(reverse("trial_manage", args=[lesson.manage_token]))


def tutor_emails() -> list[str]:
    tutors = User.objects.filter(is_active=True).exclude(email="")
    return [u.email for u in tutors if u.is_tutor]


def reply_to_addresses() -> list[str]:
    """Where replies to the site's emails go: REPLY_TO_EMAIL if set, else the tutors' own emails."""
    return [settings.REPLY_TO_EMAIL] if settings.REPLY_TO_EMAIL else tutor_emails()


def tutor_name() -> str:
    tutor = next((u for u in User.objects.filter(is_active=True).order_by("pk") if u.is_tutor), None)
    return tutor.name if tutor else ""


def lesson_noun(lesson: Lesson) -> str:
    return "free trial lesson" if lesson.kind == Lesson.Kind.TRIAL else "Japanese lesson"


def greeting_name(lesson: Lesson) -> str:
    """What the emails call them: their first name ("Mia" for "Mia Tanaka")."""
    name = (lesson.attendee_name or "").strip()
    return name.split()[0] if name else "there"


def subject_for(event: str, lesson: Lesson) -> str:
    return SUBJECTS[event].format(what=lesson_noun(lesson))


def refusal_context(lesson: Lesson, now: datetime) -> dict:
    reason = refusal_for(lesson, now)
    return {"refusal": reason, "is_student": reason == STUDENT_EMAIL, "login_url": site_url(reverse("login"))}


def change_window(lesson: Lesson, zone_name: str, now: datetime) -> dict:
    """Whether they can still change or cancel it themselves, and until when (in their zone).
    Inside the notice period they can't, so the emails ask them to reply instead."""
    config = BookingSettings.load()
    until = lesson.start - timedelta(hours=config.notice_hours)
    return {"changeable": BookingService(now).can_change(lesson, config), "change_until": in_zone(until, zone_name)}


class LessonMailer:
    """Builds and sends the emails about one lesson. Replies to attendee emails reach the tutor.
    `now` is the sending time (the reminder job passes its own), which decides if it can still change."""

    def __init__(self, lesson: Lesson, now: datetime | None = None):
        self.lesson = lesson
        self.now = now or timezone.now()

    def context(self, event: str, zone_name: str) -> dict:
        """Times written out in the given zone (the reader's)."""
        return {
            "lesson": self.lesson, "event": event, "tz": zone(zone_name).key,
            "start": in_zone(self.lesson.start, zone_name), "end": in_zone(self.lesson.end, zone_name),
            "manage_url": manage_url(self.lesson), "calendar_url": site_url(reverse("tutor_calendar")),
            "confirm_url": confirm_url(self.lesson), "book_url": site_url(reverse("trial_book")),
            "tutor_name": tutor_name(), "what": lesson_noun(self.lesson),
            "greeting_name": greeting_name(self.lesson),
        } | change_window(self.lesson, zone_name, self.now) | (
            offer_context(self.lesson, zone_name) if event in FOLLOWUP_EVENTS else {}) | (
            refusal_context(self.lesson, self.now) if event == "refused" else {})

    def attendee_zone(self) -> str:
        return self.lesson.attendee_time_zone or self.tutor_zone

    @property
    def tutor_zone(self) -> str:
        return BookingSettings.load().time_zone

    def tutor_recipients(self) -> list[str]:
        return tutor_emails()

    def reply_to(self) -> list[str]:
        return reply_to_addresses()

    def their_time(self) -> dict:
        theirs = self.lesson.attendee_time_zone
        return {"their_start": their_time(self.lesson.start, theirs, self.tutor_zone), "their_tz": theirs}

    # --- sending -------------------------------------------------------------
    def send(self, event: str, notify_tutor: bool = True) -> bool:
        """Sends each email; one failing never stops the others. True if none failed."""
        results = [self._safe(build, event) for build in self._builders(notify_tutor)]
        return all(results)

    def build_all(self, event: str, notify_tutor: bool = True) -> list[EmailMessage]:
        """The emails `send` would send, without sending them (for the preview page)."""
        return [msg for build in self._builders(notify_tutor) if (msg := build(event))]

    def _builders(self, notify_tutor: bool):
        return [self.to_attendee, self.to_tutor] if notify_tutor else [self.to_attendee]

    def _safe(self, build, event) -> bool:
        try:
            msg = build(event)
            if msg:
                msg.send()
            return True
        except Exception:  # never break a booking because email failed
            logger.exception("Couldn't send %s email for lesson %s", event, self.lesson.pk)
            return False

    # --- the emails ----------------------------------------------------------
    def to_attendee(self, event: str) -> EmailMessage | None:
        if not self.lesson.attendee_email:
            return None
        template = "scheduling/emails/" + TEMPLATES.get(event, "attendee.txt")
        email = BrandedEmail(template, self.context(event, self.attendee_zone()))
        msg = email.message(subject_for(event, self.lesson), [self.lesson.attendee_email], self.reply_to())
        if event not in NO_CALENDAR_FILE:
            calendar_file = single_lesson(self.lesson, cancelled=event == "cancelled")
            msg.attach("lesson.ics", calendar_file, "text/calendar")
        return tagged(msg, event)

    def to_tutor(self, event: str) -> EmailMessage | None:
        recipients = self.tutor_recipients()
        if not recipients or event not in TUTOR_EVENTS:
            return None
        context = self.context(event, self.tutor_zone)
        name = " ".join(self.lesson.attendee_name.split())  # a line break would stop the email
        subject = f"{self.lesson.get_kind_display()} {event}: {name}, {context['start']:%a %d %b %H:%M}"
        email = BrandedEmail("scheduling/emails/tutor", {**context, **self.their_time()})
        return tagged(email.message(subject, recipients), f"tutor-{event}")
