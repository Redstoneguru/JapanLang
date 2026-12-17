from datetime import timedelta

import pytest
from django.utils import timezone

from leads.trial_stage import BOOKED, HAD, NONE, next_open_week, trial_stage
from scheduling.models import BookingSettings, Prospect

from .conftest import make_trial

pytestmark = pytest.mark.django_db
NOW = timezone.now()


def test_no_trials_means_none():
    assert trial_stage("mia@example.com", NOW) == NONE and trial_stage("", NOW) == NONE


def test_a_coming_trial_is_booked_whatever_the_emails_case():
    make_trial("MIA@example.com", NOW + timedelta(days=1))
    assert trial_stage("mia@example.com", NOW) == BOOKED


def test_a_trial_waiting_for_its_confirmation_click_counts_as_booked():
    make_trial("mia@example.com", NOW + timedelta(days=1), status="pending")
    assert trial_stage("mia@example.com", NOW) == BOOKED


def test_a_past_trial_means_had():
    make_trial("mia@example.com", NOW - timedelta(days=2))
    assert trial_stage("mia@example.com", NOW) == HAD


def test_cancelled_trials_dont_count():
    make_trial("mia@example.com", NOW + timedelta(days=1), status="cancelled")
    make_trial("mia@example.com", NOW - timedelta(days=1), status="cancelled")
    assert trial_stage("mia@example.com", NOW) == NONE


def test_another_spelling_of_the_address_counts():
    make_trial("M.ia+trial@googlemail.com", NOW + timedelta(days=1))
    assert trial_stage("mia@gmail.com", NOW) == BOOKED


def test_the_accounts_own_trial_counts_under_any_address(learner):
    trial = make_trial("old@example.com", NOW - timedelta(days=2))
    Prospect.objects.filter(pk=trial.prospect_id).update(account=learner)
    assert trial_stage("new@example.com", NOW) == NONE
    assert trial_stage("new@example.com", NOW, learner) == HAD


def test_no_weekly_cap_means_no_next_week():
    assert next_open_week(BookingSettings.load(), NOW) is None


def test_a_full_week_points_to_the_next_one():
    config = BookingSettings.load()
    config.max_trials_per_week = 1
    config.save()
    make_trial("ben@example.com", NOW + timedelta(minutes=30))
    week = next_open_week(config, NOW)
    this_week = timezone.localdate(NOW, config.zone)
    assert week.weekday() == 0 and week > this_week and (week - this_week).days <= 7
