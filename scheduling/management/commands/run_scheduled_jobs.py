"""Run the timed jobs forever: lesson reminders every 15 minutes, the prospect purge daily at 4:00,
and clearing expired sessions daily at 4:30.

Started by the "scheduler" service in docker-compose.prod.yml; no crontab needed.
"""

from django.core.management.base import BaseCommand

from scheduling.job_runner import JOBS, Scheduler


class Command(BaseCommand):
    help = "Run lesson reminders and the prospect purge on schedule (keeps running)."

    def handle(self, *args, **options):
        names = ", ".join(f"{job.command} ({job.when})" for job in JOBS)
        self.stdout.write(f"Scheduler started: {names}", ending="\n")
        self.stdout.flush()
        Scheduler(JOBS).run_forever()
