"""Prospects (people who booked a free trial): one record per person, turning them into
students, the tutor's Prospects page, and clearing out old details.

A prospect only appears to the tutor once they've confirmed a booking from their
email. Bookings nobody confirmed are removed, never shown.
"""

from datetime import datetime, timedelta

from django.db import transaction
from django.db.models import Max, Min, Q

from .email_keys import same_inbox
from .models import Lesson, Prospect
from .trials import CONFIRM_LINK_WORKS_FOR
# What they told the tutor first brought them keeps the first booking's answer. Everything
# else takes the newest, including the utm_* tags: the funnel page's nudge table counts the
# booking a nudge led to. The name takes the newest unless it only repeats the start of the
# earlier one (see _fuller_name).
FIRST_TOUCH = ("heard_from",)
LATEST = ("message", "level", "goals", "preferred_times", "time_zone", "utm_source", "utm_medium", "utm_campaign")
_CONFIRMED = [Lesson.Status.SCHEDULED, Lesson.Status.CANCELLED]  # a pending booking is never cancelled, only removed


def discard_lesson(lesson: Lesson) -> None:
    """Remove a trial nobody confirmed, and its prospect if that was their only booking."""
    prospect = lesson.prospect
    lesson.delete()
    if prospect is not None and not prospect.lessons.exists():
        prospect.delete()


def _same_person(prospect: Prospect):
    return Prospect.objects.filter(email__iexact=prospect.email).exclude(pk=prospect.pk)


@transaction.atomic
def merge_with_earlier(prospect: Prospect) -> Prospect:
    """Keep one record per person: on confirming a booking, fold this prospect into an
    earlier one with the same email (see FIRST_TOUCH and LATEST) and return the survivor."""
    earlier = _same_person(prospect).filter(lessons__status__in=_CONFIRMED).order_by("created_at").first()
    if earlier is None:
        return prospect
    _fold_details(prospect, into=earlier)
    earlier.save()
    prospect.lessons.update(prospect=earlier)
    prospect.delete()
    return earlier


def _fold_details(newer: Prospect, into: Prospect) -> None:
    """Fill what the earlier record lacks; its answers give way to newer ones."""
    for field in FIRST_TOUCH + LATEST:
        value = getattr(newer, field)
        if value and (field in LATEST or not getattr(into, field)):
            setattr(into, field, value)
    into.name = _fuller_name(into.name, newer.name)
    into.account = into.account or newer.account
    _start_afresh(into)


def _start_afresh(prospect: Prospect) -> None:
    """A new trial needs a new verdict: whether they came to the last one, and the tutor's recap
    of it, would otherwise drive this trial's follow-up emails."""
    if prospect.status in (Prospect.Status.ATTENDED, Prospect.Status.NO_SHOW):
        prospect.status, prospect.recap = Prospect.Status.NEW, ""


def _fuller_name(earlier: str, newer: str) -> str:
    """The newer name, unless it only repeats the start of the earlier one: booking again while
    logged in fills in just the account's first name ("Hana" after "Hana Tanaka")."""
    if not newer or earlier.casefold().startswith(newer.strip().casefold()):
        return earlier or newer
    return newer


def convert_prospect(prospect: Prospect, student) -> int:
    """Make a prospect a student: every prospect record with their email (any spelling that
    reaches the same inbox) is linked to the account, their lessons move over, and their time
    zone comes too. Returns lessons moved."""
    same = same_inbox(Prospect.objects.filter(student__isnull=True), prospect.email) | Prospect.objects.filter(pk=prospect.pk)
    ids = list(same.values_list("pk", flat=True))
    Prospect.objects.filter(pk__in=ids).update(student=student, account=student, status=Prospect.Status.STUDENT)
    if not student.time_zone and prospect.time_zone:
        student.time_zone = prospect.time_zone
        student.save(update_fields=["time_zone"])
    return Lesson.objects.filter(prospect__in=ids).update(student=student)


# ---------- the tutor's Prospects page ----------
def confirmed_prospects(now: datetime):
    """Prospects who confirmed at least one booking, with their next and last trial times."""
    scheduled = Q(lessons__status=Lesson.Status.SCHEDULED)
    return (
        Prospect.objects.filter(lessons__status__in=_CONFIRMED).distinct()
        .annotate(
            next_trial=Min("lessons__start", filter=scheduled & Q(lessons__end__gt=now)),
            last_trial=Max("lessons__start", filter=scheduled & Q(lessons__end__lte=now)),
        )
    )


def prospect_sections(now: datetime) -> dict:
    """Upcoming trials, past trials waiting for the tutor's decision, people already
    decided on, and people who cancelled without booking again."""
    sections = {"upcoming": [], "to_decide": [], "decided": [], "cancelled": []}
    for p in confirmed_prospects(now).order_by("-created_at"):
        sections[_section(p)].append(p)
    sections["upcoming"].sort(key=lambda p: p.next_trial)
    return sections


def _section(p: Prospect) -> str:
    if p.next_trial:
        return "upcoming"
    if p.status != Prospect.Status.NEW:
        return "decided"
    return "to_decide" if p.last_trial else "cancelled"


# ---------- clearing out ----------
def discard_unconfirmed(now: datetime) -> int:
    """Remove trial bookings whose confirmation link has run out. Returns how many."""
    stale = Lesson.objects.filter(status=Lesson.Status.PENDING, hold_until__lt=now - CONFIRM_LINK_WORKS_FOR)
    lessons = list(stale.select_related("prospect"))
    for lesson in lessons:
        discard_lesson(lesson)
    return len(lessons)


def old_prospects(now: datetime, months: int):
    """Prospects who never became students and have had no lesson for `months` months."""
    cutoff = now - timedelta(days=30 * months)
    recent = Lesson.objects.filter(start__gte=cutoff, prospect__isnull=False).values("prospect_id")
    return Prospect.objects.filter(student__isnull=True, created_at__lt=cutoff).exclude(pk__in=recent)
