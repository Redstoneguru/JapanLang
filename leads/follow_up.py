"""The follow-up emails after a free guide: six emails over two weeks, then nothing.

The order follows the usual nurture shape: useful value first (a tip for their guide, the
tutor's story, the free flashcards), then social proof, then the reasons people hold back,
then a last soft nudge. Each email has one job: the value emails mention the trial only in
a P.S.; the last three carry the trial button.

Who gets them: people who confirmed a free PDF guide and said yes to email (the tick box,
or the one-click yes on the download page). Day 0 is the guide email itself; the days
below count from their yes (Lead.consent_at).

They stop for good when the person books a trial (or has had one), becomes a student,
unsubscribes, or their address bounces or marks us as spam. Each email ends with "Book a
free trial", tagged with the post that brought them, so /funnel/ still credits that post.

Sending runs every hour in the "scheduler" service (send_follow_up_emails), at most
MAX_PER_RUN emails at a time. An email over LATE_BY late is skipped, never sent in a
burst: after an outage, or for people who said yes before the emails were switched on.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta

from accounts.models import User
from deliverability.models import EmailProblem
from scheduling.email_keys import email_key, same_inbox

from .models import FollowUp, Lead
from .trial_stage import NONE, trial_stage

LATE_BY = timedelta(days=2)
MAX_PER_RUN = 100


@dataclass(frozen=True)
class Step:
    day: int
    template: str  # leads/emails/follow_up/<template>.txt and .html
    subject: str
    by_guide: tuple[tuple[str, str], ...] = ()  # (guide slug, subject) where the email is tailored to the guide

    def subject_for(self, guide: str) -> str:
        return dict(self.by_guide).get(guide, self.subject)


TIP_SUBJECTS = (
    ("learn-hiragana", "The 3 hiragana pairs everyone mixes up"),
    ("manga-sound-effects", "The one-letter trick for manga sound effects"),
    ("manga-vs-real-japanese", "The manga word for \"I\" to avoid in real life"),
    ("top-100-manga-words", "The manga word that also means \"no thanks\""),
)
STEPS = (
    Step(1, "day_1", "The 3 hiragana pairs everyone mixes up", TIP_SUBJECTS),
    Step(3, "day_3", "A bit about me (and a question for you)"),
    Step(5, "day_5", "5 minutes a day is enough"),
    Step(7, "day_7", "How Rick got his motivation back"),
    Step(10, "day_10", "\"My Japanese isn't good enough yet\""),
    Step(14, "day_14", "Last note from me about a free lesson"),
)
TIP_GUIDES = {slug for slug, _ in TIP_SUBJECTS}
LAST_DAY = STEPS[-1].day
# Older yeses have nothing left to send. One day more than that, so a last email that came
# due too late is still passed over and the sequence marked as ended.
WINDOW = timedelta(days=LAST_DAY + 1) + LATE_BY


def due_step(last_day: int, started: datetime, now: datetime) -> Step | None:
    """The latest email that's due and not sent yet. Earlier unsent ones are passed over."""
    due = [s for s in STEPS if s.day > last_day and started + timedelta(days=s.day) <= now]
    return due[-1] if due else None


def is_late(step: Step, started: datetime, now: datetime) -> bool:
    return now - (started + timedelta(days=step.day)) > LATE_BY


def recipients(now: datetime) -> dict[str, Lead]:
    """Everyone who may be due an email, by inbox: their earliest guide with a yes."""
    leads = Lead.objects.filter(marketing_consent=True, confirmed_at__isnull=False, consent_at__gte=now - WINDOW)
    first: dict[str, Lead] = {}
    for lead in leads.exclude(guide=Lead.APP_SIGNUP).order_by("consent_at"):
        first.setdefault(email_key(lead.email), lead)
    return first


def why_stop(lead: Lead, now: datetime) -> str:
    """Why this person's follow-ups should end now ("" if they carry on)."""
    if EmailProblem.objects.filter(email=lead.email.lower()).exists():
        return FollowUp.Ending.BOUNCED
    if same_inbox(User.objects.filter(role=User.Role.STUDENT), lead.email).exists():
        return FollowUp.Ending.STUDENT
    return FollowUp.Ending.TRIAL if trial_stage(lead.email, now, lead.account) != NONE else ""
