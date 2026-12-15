"""Free learners can delete their own account from Settings (the privacy notes promise it).

Deleting the account removes its study history, decks and notes (they belong to the
account), plus everything else kept under its email: free-guide requests (Lead) and past
trial bookings (Prospect, with their lessons). Only for a confirmed email: anyone can sign up
with someone else's address, and must not be able to delete that person's records. A trial
that's still coming up has to be cancelled first, so the tutor isn't left waiting for
someone whose details are gone.

Students can't delete themselves: their lessons and notes are shared with the tutor, so
they ask the tutor, who deletes them (or a prospect) from their page: TutorDeletion below.
"""

import logging

from django.db import transaction
from django.utils import timezone

from leads.models import Lead
from leads.trial_stage import BOOKED, trial_stage
from scheduling.models import Lesson, Prospect

from .models import User

logger = logging.getLogger(__name__)
ASK_THE_TUTOR = "Your account has lessons and shared notes, so please ask your tutor to delete it."
CANCEL_TRIAL_FIRST = ("You have a free trial coming up. Please cancel it first, using the link in its confirmation "
                      "email, then come back here.")


def why_not_deletable(user: User) -> str:
    """Why this account can't be deleted by its owner right now, or "" if it can."""
    if not user.is_learner:
        return ASK_THE_TUTOR
    if trial_stage(user.email, timezone.now()) == BOOKED:
        return CANCEL_TRIAL_FIRST
    return ""


@transaction.atomic
def delete_account(user: User) -> None:
    """Deletes the account and every record kept under its email."""
    email = user.email if user.email_confirmed else ""  # an unproved address may be someone else's
    if email:
        Lead.objects.filter(email__iexact=email).delete()
        Prospect.objects.filter(email__iexact=email).delete()  # their trial lessons go with them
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
        """The account, its lessons and notes, its trial records, and its records by email if confirmed."""
        Prospect.objects.filter(student=user).delete()
        logger.info("The tutor deleted account %s", user.pk)
        delete_account(user)

    @staticmethod
    @transaction.atomic
    def delete_prospect(prospect: Prospect) -> None:
        """The prospect, their trial lessons, and their free-guide requests."""
        Lead.objects.filter(email__iexact=prospect.email).delete()
        logger.info("The tutor deleted prospect %s", prospect.pk)
        prospect.delete()
