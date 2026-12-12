"""Every email the site sends, built from made-up people so the tutor can read them.

Nothing here is saved or sent: the lessons, prospect and student are unsaved
objects, and the messages are built with the same code that sends the real ones.
"""

from dataclasses import dataclass, field
from datetime import datetime, time, timedelta

from django.core.mail import EmailMessage
from django.utils import timezone

from accounts.invites import invite_email
from accounts.models import User

from .emails import LessonMailer, tutor_emails
from .feed import site_url
from .models import BookingSettings, Lesson, Prospect

PLACEHOLDER_TUTOR = "you@yourdomain.com"


@dataclass
class Preview:
    title: str
    when: str
    messages: list[EmailMessage] = field(default_factory=list)


class PreviewMailer(LessonMailer):
    """Sends to the tutor's real address if there is one, otherwise to a placeholder."""

    def tutor_recipients(self) -> list[str]:
        return tutor_emails() or [PLACEHOLDER_TUTOR]


def _start() -> datetime:
    """17:00 three days from now, on the tutor's clock."""
    config = BookingSettings.load()
    day = timezone.localdate(timezone.now(), config.zone) + timedelta(days=3)
    return datetime.combine(day, time(17), tzinfo=config.zone)


def sample_trial() -> Lesson:
    prospect = Prospect(
        name="Mia Tanaka", email="mia@example.com", time_zone="Europe/London", level=Prospect.Level.KANA,
        goals="Travel to Japan next spring and order food without pointing.",
        preferred_times="Weekday evenings", heard_from="A friend", message="Looking forward to it!",
    )
    return _lesson(Lesson.Kind.TRIAL, BookingSettings.load().trial_minutes, prospect=prospect)


def sample_lesson() -> Lesson:
    student = User(username="aiko", email="aiko@example.com", time_zone="America/New_York")
    return _lesson(Lesson.Kind.LESSON, BookingSettings.load().lesson_minutes, student=student)


def _lesson(kind, minutes, **attendee) -> Lesson:
    start = _start()
    link = BookingSettings.load().default_meeting_link or "https://meet.example.com/your-room"
    return Lesson(kind=kind, start=start, end=start + timedelta(minutes=minutes), meeting_link=link, **attendee)


TRIAL_EMAILS = [
    ("confirm", "Confirm your trial", "Right after someone books. The time is held for 30 minutes until they click."),
    ("booked", "Trial booked", "When they confirm. You get the second email, with their answers."),
    ("changed", "Trial moved", "When they (or you) move it."),
    ("cancelled", "Trial cancelled", "When they (or you) cancel a confirmed trial."),
    ("reminder", "Day-before reminder", "Within 24 hours of the trial (by the reminder job, which runs every 15 minutes)."),
    ("soon", "One-hour reminder", "About an hour before the trial."),
    ("followup", "Follow-up", "2 hours after the trial, unless you've marked them as a no-show or not a fit."),
]
LESSON_EMAILS = [
    ("booked", "Lesson booked", "When a student books, or you add a lesson for them."),
    ("changed", "Lesson moved", "When a lesson moves."),
    ("cancelled", "Lesson cancelled", "When a lesson is cancelled."),
    ("reminder", "Lesson reminder", "Within 24 hours of a lesson."),
]


def all_previews() -> dict[str, list[Preview]]:
    trial, lesson = PreviewMailer(sample_trial()), PreviewMailer(sample_lesson())
    return {
        "Free trials (prospects)": [Preview(t, w, trial.build_all(e)) for e, t, w in TRIAL_EMAILS],
        "Lessons (students)": [Preview(t, w, lesson.build_all(e)) for e, t, w in LESSON_EMAILS],
        "Accounts": [invite_preview()],
    }


def invite_preview() -> Preview:
    student = User(username="mia", email="mia@example.com")
    msg = invite_email(student, link=site_url("/welcome/…/…/"))
    return Preview("Invitation", "When you create a student account with \"Email them an invitation\" ticked.", [msg])
