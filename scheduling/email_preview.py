"""Every email the site sends, built from made-up people so the tutor can read them.

Nothing here is saved or sent: the lessons, prospect and student are unsaved
objects, and the messages are built with the same code that sends the real ones.
"""

from datetime import datetime, time, timedelta

from django.utils import timezone

from accounts.models import User

from .account_previews import account_previews, signup_previews
from .follow_up_previews import follow_up_previews
from .emails import LessonMailer, reply_to_addresses, tutor_emails
from .models import BookingSettings, Lesson, Prospect
from .preview import Preview

PLACEHOLDER_TUTOR = "you@yourdomain.com"


class PreviewMailer(LessonMailer):
    """Uses the tutor's real addresses if there are any, otherwise a placeholder."""

    def tutor_recipients(self) -> list[str]:
        return tutor_emails() or [PLACEHOLDER_TUTOR]

    def reply_to(self) -> list[str]:
        return reply_to_addresses() or [PLACEHOLDER_TUTOR]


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
    ("reminder", "Two-day reminder", "About 48 hours before the trial, while it can still be changed (by the reminder "
                                     "job, which runs every 15 minutes). Not sent for a trial booked less than 48 hours ahead."),
    ("soon", "One-hour reminder", "About an hour before the trial."),
    ("followup", "Follow-up", "2 hours after you mark the trial \"Attended\" (or a day after it, if you don't mark it): your prices, a few open times and a link to pick a first lesson. "
                              "Includes your recap line if you've written one on their prospect page."),
    ("followup-2", "Day-3 follow-up", "3 days after the trial, unless they've booked a lesson, replied (you ticked "
                                      "\"pause\"), or you've marked them a no-show or not a fit."),
    ("followup-3", "Day-10 follow-up", "10 days after the trial, the last one, with the same stop rules."),
    ("noshow", "Missed trial", "When you mark someone \"Didn't show up\": a friendly note with a link to book again."),
]
LESSON_EMAILS = [
    ("booked", "Lesson booked", "When a student books, or you add a lesson for them."),
    ("changed", "Lesson moved", "When a lesson moves."),
    ("updated", "Lesson details changed", "When you change a lesson's meeting link or length (not its start time)."),
    ("cancelled", "Lesson cancelled", "When a lesson is cancelled."),
    ("reminder", "Lesson reminder", "About 48 hours before a lesson, while it can still be changed. Not sent for a "
                                    "lesson booked or moved less than 48 hours ahead: its booking email is enough."),
    ("soon", "One-hour reminder", "About an hour before the lesson, with the link to join."),
]


FOLLOW_UPS = "Follow-ups after a free guide (tips and trial offers)"  # plain layout on purpose (leads/follow_up.py)
SENT_BEFORE = {"reminder": timedelta(hours=47), "soon": timedelta(minutes=55)}  # when the reminder job sends them


def preview(lesson: Lesson, event: str, title: str, when: str) -> Preview:
    """The emails as sent at their real moment: reminders inside the notice period can't offer changes."""
    now = lesson.start - SENT_BEFORE[event] if event in SENT_BEFORE else None
    return Preview(title, when, PreviewMailer(lesson, now).build_all(event))


def all_previews() -> dict[str, list[Preview]]:
    trial, lesson = sample_trial(), sample_lesson()
    return {
        "Free trials (prospects)": [preview(trial, e, t, w) for e, t, w in TRIAL_EMAILS],
        "Lessons (students)": [preview(lesson, e, t, w) for e, t, w in LESSON_EMAILS],
        "Free guides and sign-up": signup_previews(),
        FOLLOW_UPS: follow_up_previews(),
        "Accounts": account_previews(),
    }

