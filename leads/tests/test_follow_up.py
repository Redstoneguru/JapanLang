"""Who gets the follow-up emails after a free guide, which one is due, and when they stop."""

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import User
from deliverability.models import EmailProblem
from leads.follow_up import LATE_BY, STEPS, due_step, is_late, recipients, why_stop
from leads.models import FollowUp, Lead

from .conftest import make_lead, make_trial

pytestmark = pytest.mark.django_db
NOW = timezone.now()


# ---------- the schedule ----------
def test_six_emails_over_two_weeks():
    assert [s.day for s in STEPS] == [1, 3, 5, 7, 10, 14]


def test_nothing_is_due_on_day_zero():
    assert due_step(0, NOW, NOW + timedelta(hours=23)) is None


def test_day_one_is_due_after_a_day():
    assert due_step(0, NOW, NOW + timedelta(days=1)).day == 1


def test_a_sent_step_is_not_due_again():
    assert due_step(1, NOW, NOW + timedelta(days=2)) is None


def test_the_latest_due_step_wins_over_missed_ones():
    assert due_step(0, NOW, NOW + timedelta(days=5, hours=1)).day == 5


def test_a_step_is_late_only_after_the_grace_period():
    step = STEPS[0]
    assert not is_late(step, NOW, NOW + timedelta(days=1) + LATE_BY)
    assert is_late(step, NOW, NOW + timedelta(days=1) + LATE_BY + timedelta(minutes=1))


# ---------- who is in it ----------
def test_a_confirmed_lead_with_a_yes_is_a_recipient():
    lead = make_lead()
    assert recipients(NOW) == {"kai@example.com": lead}


@pytest.mark.parametrize("extra", [{"consent": False}, {"confirmed": False}, {"guide": Lead.APP_SIGNUP}, {"days_ago": 30}])
def test_who_is_left_out(extra):
    make_lead(now=NOW, **extra)
    assert recipients(NOW) == {}


def test_one_person_with_two_guides_and_spellings_counts_once_from_their_first_yes():
    first = make_lead("kai.lee@gmail.com", days_ago=3, now=NOW)
    make_lead("kailee+jp@gmail.com", guide="learn-hiragana", days_ago=1, now=NOW)
    assert recipients(NOW) == {"kailee@gmail.com": first}


# ---------- when it stops ----------
def test_nothing_stops_a_plain_lead():
    assert why_stop(make_lead(), NOW) == ""


def test_a_booked_trial_stops_it():
    lead = make_lead()
    make_trial("kai@example.com", NOW + timedelta(days=2))
    assert why_stop(lead, NOW) == FollowUp.Ending.TRIAL


def test_a_past_trial_under_another_spelling_stops_it():
    lead = make_lead("kai.lee@gmail.com")
    make_trial("kailee@gmail.com", NOW - timedelta(days=2))
    assert why_stop(lead, NOW) == FollowUp.Ending.TRIAL


def test_becoming_a_student_stops_it():
    lead = make_lead()
    User.objects.create_user("kai", email="Kai@example.com", password="pw", role=User.Role.STUDENT)
    assert why_stop(lead, NOW) == FollowUp.Ending.STUDENT


def test_a_bounce_stops_it():
    lead = make_lead()
    EmailProblem.objects.create(email="kai@example.com", kind=EmailProblem.Kind.BOUNCED, occurred_at=NOW)
    assert why_stop(lead, NOW) == FollowUp.Ending.BOUNCED
