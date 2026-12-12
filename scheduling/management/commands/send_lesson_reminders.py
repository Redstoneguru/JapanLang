"""Send the timed lesson emails and tidy up unconfirmed trial bookings.

- a reminder for lessons in the next 24 hours, and one an hour before a free trial
- a follow-up email 2 hours after a free trial
- removes trial bookings nobody confirmed (after the 2-day confirmation link runs out)

Run it every 15 minutes from cron:
    */15 * * * * docker compose -f docker-compose.prod.yml exec -T web python manage.py send_lesson_reminders
"""

from django.core.management.base import BaseCommand
from django.utils import timezone

from scheduling.prospects import discard_unconfirmed
from scheduling.reminders import send_due


class Command(BaseCommand):
    help = "Send lesson reminders and trial follow-ups, and remove unconfirmed trial bookings."

    def handle(self, *args, **options):
        now = timezone.now()
        sent = send_due(now)
        removed = discard_unconfirmed(now)
        self.stdout.write(
            f"Sent {sent['reminder']} reminder(s), {sent['soon']} one-hour reminder(s) and "
            f"{sent['followup']} follow-up(s). Removed {removed} unconfirmed booking(s)."
        )
