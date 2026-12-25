"""Running the follow-up emails: what goes out, once, and what stops or skips them."""

from datetime import timedelta
from unittest import mock

import pytest
from django.core.management import call_command
from django.utils import timezone

from leads.follow_up_run import FollowUpRun, switched_on
from leads.models import FollowUp
from leads.unsubscribe import unsubscribe

from .conftest import make_lead, make_trial

pytestmark = pytest.mark.django_db
NOW = timezone.now()


@pytest.fixture(autouse=True)
def switched_on_settings(settings):
    settings.FOLLOW_UP_EMAILS_ON = True
    settings.POSTAL_ADDRESS = "JapanLang, PO Box 1, Springfield"


def run(days_later: float, limit: int = 100) -> int:
    return FollowUpRun(NOW + timedelta(days=days_later), limit=limit).run()


def progress(email="kai@example.com") -> FollowUp:
    return FollowUp.objects.get(email_key=email)


# ---------- switching on ----------
def test_off_until_switched_on(settings, mailoutbox):
    settings.FOLLOW_UP_EMAILS_ON = False
    make_lead(now=NOW)
    assert run(1) == 0 and mailoutbox == [] and not switched_on()


def test_never_sent_without_a_postal_address(settings, mailoutbox):
    settings.POSTAL_ADDRESS = ""
    make_lead(now=NOW)
    assert run(1) == 0 and mailoutbox == []


# ---------- sending ----------
def test_day_one_goes_out_once(mailoutbox):
    make_lead(now=NOW)
    assert run(1) == 1 and run(1.5) == 0
    assert [m.subject for m in mailoutbox] == ["The one-letter trick for manga sound effects"]
    assert (progress().last_day, progress().sent_count) == (1, 1)


def test_nothing_before_day_one(mailoutbox):
    make_lead(now=NOW)
    assert run(0.9) == 0 and mailoutbox == []


def test_the_whole_sequence_then_it_ends(mailoutbox):
    make_lead(now=NOW)
    for day in (1, 3, 5, 7, 10, 14, 20):
        run(day)
    assert len(mailoutbox) == 6
    assert progress().ending == FollowUp.Ending.FINISHED and progress().sent_count == 6


def test_a_late_step_is_skipped_not_sent(mailoutbox):
    make_lead(now=NOW)
    assert run(3.5) == 1  # day 1 passed over; day 3 is still on time
    assert [m.subject for m in mailoutbox] == ["A bit about me (and a question for you)"]


def test_a_step_past_the_grace_period_is_skipped(mailoutbox):
    make_lead(now=NOW)
    assert run(1 + 2.5) == 1  # day 3 is due and on time, so it goes instead of the late day 1
    assert run(14 + 2.5) == 0  # day 14 is too late: passed over, and the sequence ends
    assert progress().ending == FollowUp.Ending.FINISHED and progress().sent_count == 1


def test_a_failed_send_is_tried_again(mailoutbox):
    make_lead(now=NOW)
    with mock.patch("leads.follow_up_email.FollowUpEmail.message", side_effect=OSError("down")):
        assert run(1) == 0
    assert progress().last_day == 0
    assert run(1.1) == 1 and len(mailoutbox) == 1


def test_at_most_the_limit_per_run(mailoutbox):
    for n in range(3):
        make_lead(f"p{n}@example.com", now=NOW)
    assert run(1, limit=2) == 2 and run(1, limit=2) == 1


def test_one_email_for_two_guides(mailoutbox):
    make_lead(now=NOW)
    make_lead(guide="learn-hiragana", now=NOW)
    assert run(1) == 1


# ---------- stopping ----------
def test_booking_a_trial_ends_it(mailoutbox):
    make_lead(now=NOW)
    make_trial("kai@example.com", NOW + timedelta(days=5))
    assert run(1) == 0 and progress().ending == FollowUp.Ending.TRIAL


def test_an_ended_sequence_never_restarts(mailoutbox):
    make_lead(now=NOW)
    trial = make_trial("kai@example.com", NOW + timedelta(days=5))
    run(1)
    trial.delete()
    assert run(3) == 0 and mailoutbox == []


def test_unsubscribing_stops_the_rest(mailoutbox):
    make_lead(now=NOW)
    run(1)
    unsubscribe("kai@example.com")
    assert run(3) == 0 and len(mailoutbox) == 1
    assert progress().ending == FollowUp.Ending.UNSUBSCRIBED


# ---------- the command ----------
def test_the_command_reports_what_it_sent(capsys, mailoutbox):
    make_lead(now=timezone.now() - timedelta(days=1, minutes=1))
    call_command("send_follow_up_emails")
    assert "Sent 1 follow-up email(s)." in capsys.readouterr().out


def test_the_command_says_when_it_is_off(settings, capsys):
    settings.FOLLOW_UP_EMAILS_ON = False
    call_command("send_follow_up_emails")
    assert "off" in capsys.readouterr().out
