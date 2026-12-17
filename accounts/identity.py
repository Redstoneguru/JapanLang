"""One person across their records: a learner or student account, the trial bookings they
made (Prospect) and the free guides they asked for (Lead).

Each record keeps a link to its account (`account`), set as soon as we know it's theirs:

- the account books a trial, or signs up (its own sign-up lead): the record was made from
  the account, with its own address;
- the account confirms its email: every record under that address becomes its own;
- a trial or guide is confirmed from the emailed link: it joins the confirmed account with
  that address, if there is one;
- just before an account changes its email, so nothing under the old address is lost.

"That address" always means any spelling that reaches the same inbox (scheduling/email_keys.py).
Records under an address the account hasn't proved are never linked by email: anyone can
sign up with someone else's address.
"""

from django.db.models import Q

from leads.models import Lead
from scheduling.email_keys import same_inbox
from scheduling.models import Lesson, Prospect
from scheduling.prospects import convert_prospect

from .models import User

ACCOUNT_ROLES = (User.Role.LEARNER, User.Role.STUDENT)


def owner_of(email: str) -> User | None:
    """The learner's or student's account that has proved it owns this inbox, if any."""
    accounts = User.objects.filter(role__in=ACCOUNT_ROLES, email_confirmed_at__isnull=False)
    return same_inbox(accounts, email).first()


def link_to_owner(record: Prospect | Lead) -> None:
    """A trial or guide just confirmed from its emailed link joins the account that owns the address."""
    owner = None if record.account_id else owner_of(record.email)
    if owner:
        link_to(record, owner)


def link_to(record: Prospect | Lead, account: User) -> None:
    """Links a record made from the account itself. A record that's already someone's stays theirs."""
    type(record).objects.filter(pk=record.pk, account__isnull=True).update(account=account)
    record.account = record.account or account


class Person:
    """Everything kept about one account holder, wherever it was saved."""

    def __init__(self, user: User):
        self.user = user

    def prospects(self):
        return self._mine(Prospect.objects.all(), Q(student=self.user))

    def leads(self):
        return self._mine(Lead.objects.all())

    def trials(self):
        return Lesson.objects.filter(kind=Lesson.Kind.TRIAL, prospect__in=self.prospects())

    def _mine(self, records, also=Q()):
        """Linked to the account, plus anything under its address once the address is proved."""
        linked = records.filter(Q(account=self.user) | also)
        return linked | same_inbox(records, self.user.email) if self.user.email_confirmed else linked

    def link_proved(self) -> None:
        """The account has proved its address: everything saved under it is now linked."""
        if self.user.email_confirmed:
            self.link_inbox(self.user.email)

    def link_inbox(self, email: str) -> None:
        """Links the records under an address the account has proved (callers make sure)."""
        for model in (Prospect, Lead):
            same_inbox(model.objects.filter(account__isnull=True), email).update(account=self.user)

    def take_trials(self) -> None:
        """They've become a student: their trial bookings, and the lessons in them, move to the account."""
        for prospect in self.prospects().filter(student__isnull=True):
            convert_prospect(prospect, self.user)
