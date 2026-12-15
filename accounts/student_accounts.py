"""Adding a student from the Students page: just a name and an email.

If that email already has a free flashcard account, it becomes a student account and
keeps its study history. Otherwise a new account is made and they're emailed a link to
choose their own password. Either way they log in with their email; the username is
made up in the background.

A free account whose email was never confirmed might not belong to the person who owns
that address (anyone can sign up with any email). Taking it on hands it to the inbox
owner instead: its password is cleared, which also logs out whoever is signed in to it,
and the invitation email lets the owner choose a new one. Its study progress is kept.
"""

from dataclasses import dataclass

from scheduling.models import Prospect
from scheduling.prospects import convert_prospect

from .invites import send_invite
from .learners import learner_with_email, make_student
from .models import User
from .usernames import suggest_username


@dataclass(frozen=True)
class AddedStudent:
    student: User
    upgraded: bool  # they already had a free flashcard account
    invited: bool = False  # the "choose your password" email went out
    handed_over: bool = False  # that account's email wasn't confirmed, so it went to the inbox owner

    @property
    def message(self) -> str:
        name = self.student.name
        if self.upgraded and not self.handed_over:
            return f"{name} already had a free flashcard account. They're now a student and keep their progress."
        start = (f"{name}'s free flashcard account never confirmed its email, so it's now a student account with a "
                 "new password to choose (progress kept)" if self.upgraded else f"Created an account for {name}")
        if self.invited:
            return f"{start}. We emailed them a link to choose a password."
        return f"{start}, but the email with a link to choose a password couldn't be sent. Check the email settings."


def add_student(name: str, email: str, prospect: Prospect | None = None) -> AddedStudent:
    """Upgrades the learner with this email, or makes a new student and emails the invitation."""
    learner = learner_with_email(email)
    if learner:
        return take_on_learner(learner, prospect)
    student = new_student(name, email)
    link_trials(student, prospect)
    return AddedStudent(student, upgraded=False, invited=send_invite(student))


def take_on_learner(learner: User, prospect: Prospect | None = None) -> AddedStudent:
    """Makes a free learner a student, keeping their progress. An unconfirmed email is
    handed to the inbox owner first, so their trial bookings can't go to someone else."""
    invited = None if learner.email_confirmed else hand_over(learner)
    make_student(learner)
    link_trials(learner, prospect)
    return AddedStudent(learner, upgraded=True, invited=bool(invited), handed_over=invited is not None)


def hand_over(learner: User) -> bool:
    """Nobody keeps access until the inbox owner chooses a new password. True if the email went out."""
    learner.set_unusable_password()
    learner.save(update_fields=["password"])
    return send_invite(learner)


def new_student(name: str, email: str) -> User:
    """A student account with no password yet: they choose one from the invitation."""
    username = suggest_username(name, email) or suggest_username("student")
    user = User(username=username, email=email.strip().lower(), first_name=name.strip())
    user.role = User.Role.STUDENT
    user.set_unusable_password()
    user.save()
    return user


def link_trials(student: User, prospect: Prospect | None = None) -> None:
    """Moves their free trial bookings to the account: the given prospect, or one with their email."""
    prospect = prospect or Prospect.objects.filter(email__iexact=student.email, student__isnull=True).first()
    if prospect:
        convert_prospect(prospect, student)
