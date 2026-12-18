"""Free learners can delete their own account from Settings (the privacy notes promise it).

Deleting the account removes its study history, decks and notes (they belong to the
account), plus its other records (accounts/identity.py): free-guide requests (Lead) and past
trial bookings (Prospect, with their lessons), including any under an address it used before.
Records found only by email count once the email is confirmed: anyone can sign up with
someone else's address, and must not be able to delete that person's records. A trial
that's still coming up has to be cancelled first, so the tutor isn't left waiting for
someone whose details are gone; so does a lesson booked from a trial's follow-up link.

Students can't delete themselves: their lessons and notes are shared with the tutor, so
they ask the tutor, who deletes them (or a prospect) from their page: TutorDeletion below.
"""

import logging

from django.db import transaction
from django.utils import timezone

from leads.learner_trial import LearnerTrial
from leads.models import Lead
from leads.trial_stage import BOOKED, trial_stage
from scheduling.email_keys import same_inbox
from scheduling.models import Lesson, Prospect

from .identity import Person
from .models import User

logger = logging.getLogger(__name__)
ASK_THE_TUTOR = "Your account has lessons and shared notes, so please ask your tutor to delete it."
CANCEL_TRIAL_FIRST = ("You have a free trial coming up. Please cancel it first, using the link in its confirmation "
                      "email, then come back here.")
CANCEL_YOUR_TRIAL = "You have a free trial coming up. Please cancel it first, then come back here."
CANCEL_LESSON_FIRST = ("You have a lesson coming up. Please cancel it first, using the link in its booking email "
                       "(or reply to that email), then come back here.")


def why_not_deletable(user: User) -> str:
    """Why this account can't be deleted by its owner right now, or "" if it can."""
    if not user.is_learner:
        return ASK_THE_TUTOR
    if trial_stage(user.email, timezone.now(), user) == BOOKED:
        return CANCEL_YOUR_TRIAL if trial_to_cancel(user) else CANCEL_TRIAL_FIRST
    return CANCEL_LESSON_FIRST if has_lesson_coming(user) else ""


def has_lesson_coming(user: User) -> bool:
    """A paid lesson booked from a trial's follow-up link (as a prospect) would be deleted with
    the account, and the tutor would wait for someone who's gone."""
    prospects = Person(user).prospects()
    return Lesson.objects.upcoming(timezone.now()).filter(prospect__in=prospects).exists()


def trial_to_cancel(user: User) -> Lesson | None:
    """Their own upcoming trial (as "Your trial" in the menu finds it), to link to when it blocks
    deleting. A trial found only under an unconfirmed address isn't shown: it may be someone
    else's, so the message points to its confirmation email instead."""
    return LearnerTrial(user).upcoming


@transaction.atomic
def delete_account(user: User) -> None:
    """Deletes the account and every record that is theirs."""
    person = Person(user)
    person.leads().delete()
    person.prospects().delete()  # their trial lessons go with them
    logger.info("Account %s deleted", user.pk)
    user.delete()


UPCOMING_FIRST = "They have lessons coming up or weekly lessons running. Cancel or stop those first, then delete."


class TutorDeletion:
    """The tutor deletes a student, learner or prospect (someone asked to be forgotten)."""

    @staticmethod
    def why_not_user(user: User) -> str:
        if user.is_tutor:
            return "Tutor accounts can't be deleted here."
        upcoming = Lesson.objects.upcoming(timezone.now()).filter(student=user).exists()
        return UPCOMING_FIRST if upcoming or user.lesson_series.filter(active=True).exists() else ""

    @staticmethod
    def why_not_prospect(prospect: Prospect) -> str:
        return UPCOMING_FIRST if Lesson.objects.upcoming(timezone.now()).filter(prospect=prospect).exists() else ""

    @staticmethod
    @transaction.atomic
    def delete_user(user: User) -> None:
        """The account, its lessons and notes, and its trial and free-guide records."""
        logger.info("The tutor deleted account %s", user.pk)
        delete_account(user)

    @staticmethod
    @transaction.atomic
    def delete_prospect(prospect: Prospect) -> None:
        """The prospect, their trial lessons, and their free-guide requests."""
        same_inbox(Lead.objects.all(), prospect.email).delete()
        logger.info("The tutor deleted prospect %s", prospect.pk)
        prospect.delete()
