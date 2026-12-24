"""One run of the follow-up emails: moves everyone who's due one step along (leads/follow_up.py)."""

import logging
from datetime import datetime

from django.conf import settings

from .follow_up import LAST_DAY, MAX_PER_RUN, due_step, is_late, recipients, why_stop
from .follow_up_email import FollowUpEmail
from .models import FollowUp, Lead

logger = logging.getLogger(__name__)


def switched_on() -> bool:
    """Only once FOLLOW_UP_EMAILS_ON is set, and never without a postal address for the footer."""
    if settings.FOLLOW_UP_EMAILS_ON and not settings.POSTAL_ADDRESS:
        logger.warning("Follow-up emails are on but POSTAL_ADDRESS is empty, so none were sent.")
    return settings.FOLLOW_UP_EMAILS_ON and bool(settings.POSTAL_ADDRESS)


class FollowUpRun:
    def __init__(self, now: datetime, limit: int = MAX_PER_RUN):
        self.now, self.limit, self.sent = now, limit, 0

    def run(self) -> int:
        """Sends what's due, up to the limit. Returns how many emails went out."""
        if not switched_on():
            return 0
        for key, lead in recipients(self.now).items():
            if self.sent >= self.limit:
                break
            self.advance(FollowUp.objects.get_or_create(email_key=key)[0], lead)
        return self.sent

    def advance(self, progress: FollowUp, lead: Lead) -> None:
        if progress.has_ended:
            return
        ending = why_stop(lead, self.now)
        if ending:
            return progress.end(ending, self.now)
        step = due_step(progress.last_day, lead.consent_at, self.now)
        if step is not None:
            self.take(progress, lead, step)

    def take(self, progress: FollowUp, lead: Lead, step) -> None:
        """Sends the step's email, or skips it if it's too late. A failed send is retried next run."""
        late = is_late(step, lead.consent_at, self.now)
        sent = not late and FollowUpEmail(lead, step).send()
        if late or sent:
            progress.passed(step.day, self.now, sent=sent)
            self.sent += int(sent)
        if progress.last_day == LAST_DAY:
            progress.end(FollowUp.Ending.FINISHED, self.now)
