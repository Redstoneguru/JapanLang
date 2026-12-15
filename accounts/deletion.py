"""Free learners can delete their own account from Settings (the privacy notes promise it).

Deleting the account removes its study history, decks and notes (they belong to the
account), plus everything else kept under its email: free-guide requests (Lead) and past
trial bookings (Prospect, with their lessons). A trial that's still coming up has to be
cancelled first, so the tutor isn't left waiting for someone whose details are gone.

Students can't delete themselves: their lessons and notes are shared with the tutor, so
they ask the tutor instead.
"""

import logging

from django.db import transaction
from django.utils import timezone

from leads.models import Lead
from leads.trial_stage import BOOKED, trial_stage
from scheduling.models import Prospect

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
    email = user.email
    if email:
        Lead.objects.filter(email__iexact=email).delete()
        Prospect.objects.filter(email__iexact=email).delete()  # their trial lessons go with them
    logger.info("Learner %s deleted their account", user.pk)
    user.delete()
