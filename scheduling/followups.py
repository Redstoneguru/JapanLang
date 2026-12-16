"""What the emails after a free trial offer: the prices, a few open lesson times in the
prospect's own time zone, and a private link to pick their first lesson themselves.

The link uses the trial's private manage token, so only the person who booked the trial
(it came to their inbox) can open it. See views_first_lesson.py for the page.
"""

import uuid
from datetime import datetime

from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from leads.profile import TUTOR

from .availability import SlotFinder
from .feed import site_url
from .models import BookingSettings, Lesson, Prospect
from .zones import in_zone

TIMES_TO_SUGGEST = 3
SOCIABLE_HOURS = range(8, 21)  # suggest starts from 8 AM to 8:59 PM in their own time zone
FOLLOWUP_EVENTS = {"followup", "followup-2", "followup-3", "noshow"}


def trial_of(prospect: Prospect) -> Lesson | None:
    """Their most recent trial, whose private token opens the first-lesson page."""
    return prospect.lessons.filter(kind=Lesson.Kind.TRIAL).order_by("-start").first()


def past_trial(token) -> Lesson | None:
    """The trial behind a first-lesson link, if it already happened and they aren't a student yet."""
    try:
        trial = Lesson.objects.scheduled().filter(manage_token=uuid.UUID(str(token)), kind=Lesson.Kind.TRIAL).first()
    except ValueError:
        return None
    ok = trial is not None and trial.end <= timezone.now() and not trial.prospect.student_id
    return trial if ok else None


def first_lesson_url(trial: Lesson) -> str:
    return site_url(reverse("first_lesson", args=[trial.manage_token]))


def suggested_times(zone_name: str, now: datetime | None = None) -> list[datetime]:
    """The first open lesson time on each of the next few days, in their time zone, skipping
    times that would be in the middle of their night (none, if every open time is)."""
    config = BookingSettings.load()
    picked, days = [], set()
    for start in SlotFinder(config, now).slots(config.lesson_minutes):
        local = in_zone(start, zone_name)
        if local.hour in SOCIABLE_HOURS and local.date() not in days:
            picked.append(local)
            days.add(local.date())
        if len(picked) == TIMES_TO_SUGGEST:
            break
    return picked


def offer_context(trial: Lesson, zone_name: str) -> dict:
    """Everything the follow-up emails mention, for the trial they're about."""
    prospect = trial.prospect
    return {
        "plans": TUTOR.plans, "times": suggested_times(zone_name), "pick_url": first_lesson_url(trial),
        "recap": prospect.recap.strip(), "goals": prospect.goals.strip(),
        "has_account": User.objects.filter(email__iexact=prospect.email).exists() if prospect.email else False,
        "flashcards_url": site_url(reverse("deck_picker")),
    }
