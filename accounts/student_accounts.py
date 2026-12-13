"""Adding a student from the Students page: just a name and an email.

If that email already has a free flashcard account, it becomes a student account and
keeps its study history. Otherwise a new account is made and they're emailed a link to
choose their own password. Either way they log in with their email; the username is
made up in the background.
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

    @property
    def message(self) -> str:
        name = self.student.name
        if self.upgraded:
            return f"{name} already had a free flashcard account. They're now a student and keep their progress."
        if self.invited:
            return f"Created an account for {name} and emailed them a link to choose a password."
        return f"Created an account for {name}, but the invitation email couldn't be sent. Check the email settings."


def add_student(name: str, email: str, prospect: Prospect | None = None) -> AddedStudent:
    """Upgrades the learner with this email, or makes a new student and emails the invitation."""
    learner = learner_with_email(email)
    if learner:
        make_student(learner)
        link_trials(learner, prospect)
        return AddedStudent(learner, upgraded=True)
    student = new_student(name, email)
    link_trials(student, prospect)
    return AddedStudent(student, upgraded=False, invited=send_invite(student))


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
