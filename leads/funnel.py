"""The funnel page's numbers: from a post to a paying student, per campaign.

People are linked by email across their records: a free-guide or sign-up Lead, a learner
account, a trial booking (Prospect), a student account. Each person counts under the
campaign of their first record (first touch). Visits are counted separately, once per
browser session (leads/tracking.py), so they have campaigns but no people.

Only people who came in through the funnel count: an email with a lead or a trial
booking. Students the tutor added directly aren't in it. With a date range, the people
are those who first arrived in it (a cohort), with everything they've done since.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta

from django.db.models import Count, Min, Sum

from accounts.models import User
from scheduling.models import Lesson, Prospect

from .models import FunnelCount, Lead

STEPS = (
    ("visits", "Visits"), ("leads", "Leads"), ("confirmed", "Confirmed email"), ("learners", "Learners"),
    ("studied", "Studied in week 1"), ("trials", "Trials"), ("students", "Students"),
)
FIRST_WEEK = timedelta(days=7)
NO_TAG = "(none)"


@dataclass
class Person:
    first_seen: datetime
    source: str
    campaign: str
    steps: set = field(default_factory=set)


@dataclass
class Row:
    source: str
    campaign: str
    counts: dict = field(default_factory=lambda: dict.fromkeys((name for name, _ in STEPS), 0))

    @property
    def cells(self) -> list[int]:
        return [self.counts[name] for name, _ in STEPS]


def _tag(value: str) -> str:
    return (value or "").strip().lower() or NO_TAG


def _lead_records():
    for lead in Lead.objects.all():
        steps = {"leads"} | ({"confirmed"} if lead.is_confirmed else set())
        yield lead.created_at, lead.email, lead.utm_source, lead.utm_campaign, steps | _app_step(lead)


def _app_step(lead: Lead) -> set:
    return {"learners"} if lead.guide == Lead.APP_SIGNUP else set()


def _trial_records():
    booked = Prospect.objects.filter(lessons__kind=Lesson.Kind.TRIAL, lessons__status=Lesson.Status.SCHEDULED)
    for p in booked.distinct():
        yield p.created_at, p.email, p.utm_source, p.utm_campaign, {"trials"}


class FunnelReport:
    """Rows per (source, campaign), most students first, with a total row."""

    def __init__(self, since: datetime | None = None):
        self.since = since
        self.people = self._people()
        self._add_account_steps()

    # ---------- people ----------
    def _people(self) -> dict[str, Person]:
        people: dict[str, Person] = {}
        for when, email, source, campaign, steps in sorted([*_lead_records(), *_trial_records()], key=lambda r: r[0]):
            person = people.setdefault(email.lower(), Person(when, _tag(source), _tag(campaign)))
            person.steps |= steps
        return {email: p for email, p in people.items() if not self.since or p.first_seen >= self.since}

    def _add_account_steps(self) -> None:
        """Learner and student accounts with these emails, and who studied in their first week."""
        users = User.objects.filter(role__in=[User.Role.LEARNER, User.Role.STUDENT], is_active=True)
        for user in users.annotate(first_review=Min("reviews__reviewed_at")).exclude(email=""):
            person = self.people.get(user.email.lower())
            if person:
                _add_account(person, user)

    # ---------- rows ----------
    @property
    def rows(self) -> list[Row]:
        rows: dict[tuple, Row] = {}
        for person in self.people.values():
            row = rows.setdefault((person.source, person.campaign), Row(person.source, person.campaign))
            for step in person.steps:
                row.counts[step] += 1
        self._add_visits(rows)
        return sorted(rows.values(), key=lambda r: [-r.counts[n] for n in ("students", "trials", "learners", "leads", "visits")])

    def _add_visits(self, rows: dict) -> None:
        for v in self._visits():
            key = (_tag(v["utm_source"]), _tag(v["utm_campaign"]))
            rows.setdefault(key, Row(*key)).counts["visits"] += v["n"]

    def _visits(self):
        visits = FunnelCount.objects.filter(event=FunnelCount.Event.VISIT)
        if self.since:
            visits = visits.filter(day__gte=self.since.date())
        return visits.values("utm_source", "utm_campaign").annotate(n=Sum("count"))

    def total(self, rows: list[Row]) -> list[dict]:
        """Each step's total and its share of the step before it."""
        totals = [sum(r.counts[name] for r in rows) for name, _ in STEPS]
        return [{"label": label, "n": n, "rate": _rate(n, totals[i - 1]) if i else None}
                for i, ((_, label), n) in enumerate(zip(STEPS, totals))]

    # ---------- extras ----------
    def app_trials(self) -> list[dict]:
        """Trials booked from an in-app nudge, per nudge (the booking's own tags, not first touch)."""
        booked = Prospect.objects.filter(utm_source="app", lessons__kind=Lesson.Kind.TRIAL,
                                         lessons__status=Lesson.Status.SCHEDULED)
        if self.since:
            booked = booked.filter(created_at__gte=self.since)
        return list(booked.values("utm_campaign").annotate(n=Count("id", distinct=True)).order_by("-n"))

    def start_steps(self) -> list[dict]:
        """The counted steps of /start/ (picking decks before signing up)."""
        steps = FunnelCount.objects.exclude(event=FunnelCount.Event.VISIT)
        if self.since:
            steps = steps.filter(day__gte=self.since.date())
        labels = dict(FunnelCount.Event.choices)
        return [{"label": labels.get(s["event"], s["event"]), "n": s["n"]}
                for s in steps.values("event").annotate(n=Sum("count")).order_by("event")]


def _add_account(person: Person, user) -> None:
    """A student who was never a free learner has no "first week" of free study to count."""
    person.steps.add("students" if user.role == User.Role.STUDENT else "learners")
    studied = user.first_review and user.first_review <= user.date_joined + FIRST_WEEK
    if studied and "learners" in person.steps:
        person.steps.add("studied")


def _rate(n: int, before: int) -> int | None:
    return round(100 * n / before) if before else None
