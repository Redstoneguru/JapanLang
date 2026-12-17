"""The rest of a person's story, for the tutor's pages (accounts/identity.py links the records).

On a learner's or student's page: the free trials they booked, what they said about
themselves when booking, and the free guides they asked for. On a prospect's page: their
flashcard progress, if they have an account, and the free guides they asked for.
"""

from dataclasses import dataclass
from datetime import datetime

from dashboard.stats import flashcard_summary
from leads.guides import GUIDES
from leads.models import Lead
from scheduling.email_keys import same_inbox
from scheduling.models import Lesson, Prospect

from .identity import Person
from .models import User


@dataclass(frozen=True)
class GuideRequest:
    title: str
    asked_on: datetime
    confirmed: bool


def guide_title(slug: str) -> str:
    return next((guide.title for guide in GUIDES if guide.slug == slug), slug)


def guide_requests(leads) -> list[GuideRequest]:
    """Free-guide requests, newest first (a flashcard sign-up isn't one)."""
    leads = leads.exclude(guide=Lead.APP_SIGNUP).order_by("-created_at")
    return [GuideRequest(guide_title(lead.guide), lead.created_at, lead.is_confirmed) for lead in leads]


class AccountHistory:
    """For a learner's or student's page."""

    def __init__(self, user: User):
        self.person = Person(user)

    def trials(self):
        """Their confirmed free trials, newest first."""
        trials = self.person.trials().exclude(status=Lesson.Status.PENDING)
        return trials.select_related("prospect").order_by("-start")

    def answers(self) -> Prospect | None:
        """The booking with the newest answers about their Japanese and goals (merged per address)."""
        booked = [Lesson.Status.SCHEDULED, Lesson.Status.CANCELLED]
        confirmed = self.person.prospects().filter(lessons__status__in=booked).distinct()
        return confirmed.order_by("-created_at").first()

    def guides(self) -> list[GuideRequest]:
        return guide_requests(self.person.leads())


class ProspectExtras:
    """For a prospect's page: the account they have (if any) and their guide requests."""

    def __init__(self, prospect: Prospect, account: User | None):
        self.prospect, self.account = prospect, account

    def flashcards(self) -> dict | None:
        return flashcard_summary(self.account) if self.account else None

    def guides(self) -> list[GuideRequest]:
        leads = same_inbox(Lead.objects.all(), self.prospect.email)
        if self.account is not None:
            leads = leads | Person(self.account).leads()
        return guide_requests(leads)
