"""Runs the site's timed jobs inside a container, so no crontab on the server is needed.

docker-compose.prod.yml starts it as the "scheduler" service:
    python manage.py run_scheduled_jobs
"""

import logging
import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from django.core.management import call_command
from django.utils import timezone

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class EveryMinutes:
    """At every multiple of `minutes` past the hour (15 → :00, :15, :30, :45)."""

    minutes: int

    def next_after(self, moment: datetime) -> datetime:
        start = moment.replace(second=0, microsecond=0)
        step = self.minutes - start.minute % self.minutes
        return start + timedelta(minutes=step)


@dataclass(frozen=True)
class DailyAt:
    """Once a day at hour:minute in the site's time zone (TIME_ZONE)."""

    hour: int
    minute: int = 0

    def next_after(self, moment: datetime) -> datetime:
        local = timezone.localtime(moment)
        today = local.replace(hour=self.hour, minute=self.minute, second=0, microsecond=0)
        return today if today > local else _same_time_tomorrow(today)


def _same_time_tomorrow(moment: datetime) -> datetime:
    naive = moment.replace(tzinfo=None) + timedelta(days=1)
    return timezone.make_aware(naive, moment.tzinfo)


@dataclass
class Job:
    """A management command and when it runs."""

    command: str
    when: EveryMinutes | DailyAt
    args: tuple = ()
    next_run: datetime | None = field(default=None, compare=False)

    def plan(self, now: datetime) -> None:
        self.next_run = self.when.next_after(now)

    def is_due(self, now: datetime) -> bool:
        return self.next_run is not None and now >= self.next_run


JOBS = (
    Job("send_lesson_reminders", EveryMinutes(15)),
    Job("send_follow_up_emails", EveryMinutes(60)),  # leads/follow_up.py; does nothing until switched on
    Job("purge_old_prospects", DailyAt(4, 0)),
    # Expired logins and visitor sessions (each new visitor makes one); Django never removes them itself.
    Job("clearsessions", DailyAt(4, 30)),
)


class Scheduler:
    """Sleeps until the next job is due, runs every due job, and keeps going if one fails."""

    def __init__(self, jobs, clock=timezone.now, sleep=time.sleep, run=call_command):
        self.jobs, self.clock, self.sleep, self.run = list(jobs), clock, sleep, run

    def start(self) -> None:
        now = self.clock()
        for job in self.jobs:
            job.plan(now)

    def tick(self) -> list[str]:
        """Waits for the next due time, then runs what is due. Returns the commands it ran."""
        wait = (min(job.next_run for job in self.jobs) - self.clock()).total_seconds()
        if wait > 0:
            self.sleep(wait)
        return [self._run(job) for job in self.jobs if job.is_due(self.clock())]

    def _run(self, job: Job) -> str:
        try:
            self.run(job.command, *job.args)
        except Exception:  # one failing job must not stop the others
            log.exception("Scheduled job %s failed", job.command)
        job.plan(self.clock())
        return job.command

    def run_forever(self) -> None:
        self.start()
        while True:
            self.tick()
