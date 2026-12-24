"""The in-container scheduler that replaces the server's crontab."""

from datetime import datetime, timedelta, timezone as dt_timezone
from zoneinfo import ZoneInfo

import pytest
from django.contrib.sessions.models import Session
from django.core.management import call_command

from scheduling.job_runner import JOBS, DailyAt, EveryMinutes, Job, Scheduler

UTC = dt_timezone.utc


def at(hour, minute, second=0, day=15):
    return datetime(2026, 12, day, hour, minute, second, tzinfo=UTC)


class FakeClock:
    """A clock that moves only when the scheduler sleeps."""

    def __init__(self, start):
        self.now, self.slept = start, []

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.slept.append(seconds)
        self.now += timedelta(seconds=seconds)


@pytest.mark.parametrize("moment, expected", [
    (at(10, 0), at(10, 15)), (at(10, 7, 30), at(10, 15)), (at(10, 59), at(11, 0)), (at(23, 50), at(0, 0, day=16)),
])
def test_every_15_minutes(moment, expected):
    assert EveryMinutes(15).next_after(moment) == expected


def test_daily_later_today(settings):
    settings.TIME_ZONE = "UTC"
    assert DailyAt(4).next_after(at(3, 0)) == at(4, 0)


def test_daily_passed_today_goes_to_tomorrow(settings):
    settings.TIME_ZONE = "UTC"
    assert DailyAt(4).next_after(at(4, 0)) == at(4, 0, day=16)


def test_daily_uses_site_time_zone(settings):
    settings.TIME_ZONE = "Asia/Tokyo"
    # 4:00 in Tokyo is 19:00 UTC the day before.
    assert DailyAt(4).next_after(at(12, 0)) == at(19, 0)
    assert DailyAt(4).next_after(at(12, 0)).tzinfo == ZoneInfo("Asia/Tokyo")


def scheduler(clock, ran, jobs=None, run=None):
    jobs = jobs or [Job("quarter", EveryMinutes(15)), Job("nightly", DailyAt(4))]
    sched = Scheduler(jobs, clock=clock, sleep=clock.sleep, run=run or (lambda name, *a: ran.append(name)))
    sched.start()
    return sched


def test_tick_sleeps_until_the_next_job_then_runs_it(settings):
    settings.TIME_ZONE = "UTC"
    clock, ran = FakeClock(at(3, 20)), []
    sched = scheduler(clock, ran)
    assert sched.tick() == ["quarter"] and clock.now == at(3, 30) and clock.slept == [600]


def test_jobs_due_together_both_run(settings):
    settings.TIME_ZONE = "UTC"
    clock, ran = FakeClock(at(3, 50)), []
    sched = scheduler(clock, ran)
    sched.tick()
    assert ran == ["quarter", "nightly"]


def test_job_is_rescheduled_after_running(settings):
    settings.TIME_ZONE = "UTC"
    clock, ran = FakeClock(at(3, 50)), []
    sched = scheduler(clock, ran)
    sched.tick(); sched.tick()
    assert ran == ["quarter", "nightly", "quarter"] and clock.now == at(4, 15)


def test_failing_job_does_not_stop_the_others(settings):
    settings.TIME_ZONE = "UTC"
    clock, ran = FakeClock(at(3, 50)), []

    def run(name, *args):
        if name == "quarter":
            raise RuntimeError("boom")
        ran.append(name)

    sched = scheduler(clock, ran, run=run)
    sched.tick(); sched.tick()
    assert ran == ["nightly"] and sched.jobs[0].next_run == at(4, 30)


def test_no_sleep_when_already_due(settings):
    settings.TIME_ZONE = "UTC"
    clock, ran = FakeClock(at(3, 50)), []
    sched = scheduler(clock, ran)
    clock.now = at(4, 5)
    sched.tick()
    assert clock.slept == [] and ran == ["quarter", "nightly"]


def test_real_jobs_are_the_crontab_ones_plus_follow_ups_and_session_cleanup():
    assert [(job.command, job.when) for job in JOBS] == [
        ("send_lesson_reminders", EveryMinutes(15)), ("send_follow_up_emails", EveryMinutes(60)),
        ("purge_old_prospects", DailyAt(4, 0)),
        ("clearsessions", DailyAt(4, 30)),
    ]


@pytest.mark.django_db
def test_real_jobs_run_without_error(capsys):
    for job in JOBS:
        call_command(job.command, *job.args)
    assert "reminder" in capsys.readouterr().out


@pytest.mark.django_db
def test_session_cleanup_removes_expired_sessions_only():
    now = datetime.now(UTC)
    Session.objects.create(session_key="old", session_data="", expire_date=now - timedelta(days=1))
    Session.objects.create(session_key="live", session_data="", expire_date=now + timedelta(days=1))
    call_command("clearsessions")
    assert list(Session.objects.values_list("session_key", flat=True)) == ["live"]
