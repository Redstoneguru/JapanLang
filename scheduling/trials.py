"""Rules for free trials: who can book one, when they can start, and the weekly limit.

A booking is only held (HOLD) until the prospect clicks the confirmation link we
email them, so a typo or someone else's address can't take up the tutor's time.
"""

from datetime import date, datetime, timedelta

from django.core import signing
from django.urls import reverse
from django.utils import timezone

from accounts.models import User

from .feed import site_url
from .email_keys import same_inbox
from .models import BookingSettings, Lesson, Prospect

HOLD = timedelta(minutes=30)
CONFIRM_LINK_WORKS_FOR = timedelta(days=2)  # after the hold, the time is theirs if still free
LAST_HOUR = timedelta(hours=1)
CONFIRM_SALT = "scheduling.trial-confirm"


STUDENT_EMAIL = "That email belongs to a student account. Please log in to book a lesson."
HAS_TRIAL_BOOKED = "You already have a free trial booked. Use the link in your confirmation email to change it."
HAD_TRIAL = "You've already had a free trial. Reply to one of our emails to arrange regular lessons."


class TrialNotAllowed(Exception):
    """Why this email can't book a trial. Safe to show to the person booking."""


def trials_for(email: str, account: User | None = None):
    """Trials booked with this email or another spelling of it (scheduling/email_keys.py), and
    any the account has (accounts/identity.py), even under an address it has since changed."""
    prospects = same_inbox(Prospect.objects.all(), email)
    if account is not None:
        prospects = prospects | Prospect.objects.filter(account=account)
    return Lesson.objects.filter(kind=Lesson.Kind.TRIAL, prospect__in=prospects)


def _is_student_email(email: str) -> bool:
    return same_inbox(User.objects.filter(role=User.Role.STUDENT), email).exists()


def check_email_may_book(config: BookingSettings, email: str, now: datetime, account: User | None = None,
                         exclude: Lesson | None = None) -> None:
    """Raise TrialNotAllowed if this email (in any spelling) belongs to a student, has a trial
    coming up, or (unless the tutor allows repeats) has already had one; the same for the
    account booking it, if any. Someone who missed their only trial may book one more.
    `exclude`: the booking being checked, which doesn't count against itself."""
    if _is_student_email(email):
        raise TrialNotAllowed(STUDENT_EMAIL)
    others = trials_for(email, account).exclude(pk=exclude.pk) if exclude else trials_for(email, account)
    if others.holding(now).filter(end__gt=now).exists():
        raise TrialNotAllowed(HAS_TRIAL_BOOKED)
    if not config.allow_repeat_trials and _has_used_trial(others, now):
        raise TrialNotAllowed(HAD_TRIAL)


def refusal_for(lesson: Lesson, now: datetime) -> str:
    """Why this held trial's email can't have it, or "" if it can. A stranger booking isn't told
    on the page (that would reveal who is a student or had a trial): the reason is emailed."""
    prospect = lesson.prospect
    try:
        check_email_may_book(BookingSettings.load(), prospect.email, now, prospect.account, exclude=lesson)
    except TrialNotAllowed as e:
        return str(e)
    return ""


def _has_used_trial(trials, now: datetime) -> bool:
    """They've had a trial. Missing your only one (marked "Didn't show up") doesn't count, once."""
    past = trials.scheduled().filter(end__lte=now)
    missed_once = past.count() == 1 and past.filter(prospect__status=Prospect.Status.NO_SHOW).exists()
    return past.exists() and not missed_once


def end_of_block_starts(window: tuple[datetime, datetime], minutes: int):
    """Trial start times packed into the last hour of an open-hours block, one after another
    (e.g. 19:00, 19:15, 19:30, 19:45 for a block ending at 20:00 and 15-minute trials)."""
    if minutes <= 0:  # a 0-minute step would never reach the end of the block
        return
    length = timedelta(minutes=minutes)
    start = max(window[0], window[1] - LAST_HOUR)
    while start + length <= window[1]:
        yield start
        start += length


class WeeklyTrialLimit:
    """Weeks (Monday to Sunday, on the tutor's clock) that already have the most trials allowed."""

    def __init__(self, config: BookingSettings, now: datetime, exclude: Lesson | None = None):
        self.config, self.now, self.exclude = config, now, exclude

    def week_of(self, moment: datetime) -> date:
        day = timezone.localdate(moment, self.config.zone)
        return day - timedelta(days=day.weekday())

    def full_weeks(self) -> set[date]:
        if not self.config.max_trials_per_week:
            return set()
        counts: dict[date, int] = {}
        for start in self._trial_starts():
            week = self.week_of(start)
            counts[week] = counts.get(week, 0) + 1
        return {week for week, n in counts.items() if n >= self.config.max_trials_per_week}

    def _trial_starts(self):
        """Confirmed trials and holds still waiting for their confirmation click, so nobody else is
        let through to confirm a week that's already full (the bot check keeps fake holds out)."""
        trials = Lesson.objects.holding(self.now).filter(kind=Lesson.Kind.TRIAL, end__gt=self.now - timedelta(days=7))
        if self.exclude is not None:
            trials = trials.exclude(pk=self.exclude.pk)
        return trials.values_list("start", flat=True)


# ---------- the confirmation link ----------
def confirm_url(lesson: Lesson) -> str:
    """A signed link only the inbox owner gets (the booking page itself never shows it)."""
    code = signing.dumps(str(lesson.manage_token), salt=CONFIRM_SALT)
    return site_url(reverse("trial_confirm", args=[code]))


MISTYPED, EXPIRED, REPLACED = "mistyped", "expired", "replaced"


def dead_code_reason(code: str) -> str:
    """Why a confirmation code finds no trial: MISTYPED (not one of ours), EXPIRED (too old),
    or REPLACED (ours and fresh, but its booking moved to a new email, and so a new link,
    or was deleted)."""
    try:
        signing.loads(code, salt=CONFIRM_SALT, max_age=CONFIRM_LINK_WORKS_FOR)
    except signing.SignatureExpired:
        return EXPIRED
    except signing.BadSignature:
        return MISTYPED
    return REPLACED


def lesson_for_code(code: str) -> Lesson | None:
    """The trial a confirmation code is for, or None if the code is wrong or too old."""
    try:
        token = signing.loads(code, salt=CONFIRM_SALT, max_age=CONFIRM_LINK_WORKS_FOR)
    except signing.BadSignature:
        return None
    return Lesson.objects.filter(manage_token=token, kind=Lesson.Kind.TRIAL).select_related("prospect").first()
