"""Send the follow-up emails that are due to free-guide leads (leads/follow_up.py).

Runs every hour in the "scheduler" service (see scheduling/job_runner.py). Does nothing
until FOLLOW_UP_EMAILS_ON and POSTAL_ADDRESS are set.
"""

from django.core.management.base import BaseCommand
from django.utils import timezone

from leads.follow_up_run import FollowUpRun, switched_on


class Command(BaseCommand):
    help = "Send the follow-up emails due to free-guide leads."

    def handle(self, *args, **options):
        if not switched_on():
            self.stdout.write("Follow-up emails are off (FOLLOW_UP_EMAILS_ON and POSTAL_ADDRESS).")
            return
        self.stdout.write(f"Sent {FollowUpRun(timezone.now()).run()} follow-up email(s).")
