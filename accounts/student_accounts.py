"""Becoming a student. Students make their own account; the tutor never makes one.

Anyone can sign up for the free flashcards, with any email, so a free account only
becomes a student account once its owner has confirmed that email. Then it keeps its
study history and gets their free trial bookings, lessons and lesson notes.

Two ways in:
- The tutor presses "Make them a student" on a confirmed learner's page (or a prospect's).
- The tutor emails a prospect a sign-up link (accounts/signup_links.py). When they've
  signed up and confirmed their email, the account becomes a student account by itself.
"""

from scheduling.email_keys import same_inbox
from scheduling.models import Prospect
from scheduling.prospects import convert_prospect

from .identity import Person
from .learners import make_student
from .models import User
from .student_welcome import send_student_welcome


class EmailNotConfirmed(Exception):
    """Only a confirmed address can become a student."""

    def __init__(self, user: User):
        self.user = user
        super().__init__(f"{user.name} hasn't confirmed their email yet, so they can't become a student. "
                         "You can resend the confirmation link from their page.")


def take_on_learner(learner: User, prospect: Prospect | None = None) -> str:
    """Makes a confirmed free learner a student, keeping their progress. Returns the message to show."""
    if not learner.email_confirmed:
        raise EmailNotConfirmed(learner)
    make_student(learner)
    link_trials(learner, prospect)
    return f"{learner.name} is now a student, with their flashcard progress and any trial lessons."


def take_on_by_hand(learner: User, prospect: Prospect | None = None) -> str:
    """The tutor's "Make them a student" button: as take_on_learner, and the learner gets an
    email saying so (accounts/student_welcome.py). A sign-up link's students see it on screen."""
    message = take_on_learner(learner, prospect)
    send_student_welcome(learner)
    return message


def link_trials(student: User, prospect: Prospect | None = None) -> None:
    """Moves their free trial bookings to the account: the given prospect, and any of theirs (accounts/identity.py)."""
    if prospect:
        convert_prospect(prospect, student)
    Person(student).take_trials()


def invited_prospect(user: User) -> Prospect | None:
    """A prospect with this account's email whom the tutor sent a sign-up link."""
    invited = Prospect.objects.filter(student__isnull=True, signup_link_sent_at__isnull=False)
    return same_inbox(invited, user.email).first()


def join_if_invited(user: User) -> bool:
    """A confirmed learner the tutor invited becomes a student by itself. True if they did."""
    prospect = invited_prospect(user) if user.is_learner and user.email_confirmed else None
    if prospect:
        take_on_learner(user, prospect)
    return prospect is not None
