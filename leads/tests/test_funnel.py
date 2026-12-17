from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import User
from leads.funnel import FunnelReport
from leads.models import FunnelCount, Lead

from .conftest import make_trial, review

pytestmark = pytest.mark.django_db
NOW = timezone.now()


def lead(email, guide="manga-sound-effects", source="tiktok", campaign="sfx", confirmed=True):
    row = Lead.objects.create(email=email, first_name="X", guide=guide, utm_source=source, utm_campaign=campaign)
    if confirmed:
        row.confirm()
    return row


def row_for(report, source, campaign):
    return next(r for r in report.rows if (r.source, r.campaign) == (source, campaign)).counts


def test_one_person_is_followed_from_lead_to_student_by_email(hiragana):
    lead("mia@example.com")
    lead("mia@example.com", guide=Lead.APP_SIGNUP, source="instagram")
    mia = User.objects.create_user("mia", email="MIA@example.com", password="pw", role=User.Role.STUDENT)
    review(mia, hiragana.cards.first())
    make_trial("mia@example.com", NOW - timedelta(days=1), utm_source="app", utm_campaign="home")
    counts = row_for(FunnelReport(), "tiktok", "sfx")
    assert counts == {"visits": 0, "leads": 1, "confirmed": 1, "learners": 1, "studied": 1, "trials": 1, "students": 1}


def test_everyone_counts_under_their_first_touch():
    lead("ben@example.com", source="TikTok", campaign="")
    make_trial("ben@example.com", NOW, utm_source="instagram")
    make_trial("kai@example.com", NOW)
    report = FunnelReport()
    assert row_for(report, "tiktok", "(none)")["trials"] == 1
    assert row_for(report, "(none)", "(none)")["trials"] == 1


def test_unconfirmed_leads_and_unconfirmed_or_cancelled_trials():
    lead("ben@example.com", confirmed=False)
    make_trial("kai@example.com", NOW, status="pending")
    make_trial("ann@example.com", NOW, status="cancelled")
    counts = row_for(FunnelReport(), "tiktok", "sfx")
    assert (counts["leads"], counts["confirmed"]) == (1, 0)
    assert all(r.counts["trials"] == 0 for r in FunnelReport().rows)


def test_studying_after_the_first_week_doesnt_count(hiragana):
    lead("mia@example.com", guide=Lead.APP_SIGNUP)
    mia = User.objects.create_user("mia", email="mia@example.com", password="pw", role=User.Role.LEARNER)
    User.objects.filter(pk=mia.pk).update(date_joined=NOW - timedelta(days=20))
    review(mia, hiragana.cards.first())
    counts = row_for(FunnelReport(), "tiktok", "sfx")
    assert counts["learners"] == 1 and counts["studied"] == 0


def test_students_who_never_were_free_learners_have_no_first_week(hiragana):
    make_trial("kai@example.com", NOW)
    kai = User.objects.create_user("kai", email="kai@example.com", password="pw", role=User.Role.STUDENT)
    review(kai, hiragana.cards.first())
    counts = row_for(FunnelReport(), "(none)", "(none)")
    assert counts["students"] == 1 and counts["studied"] == 0


def test_visits_join_their_campaigns_row():
    lead("ben@example.com")
    FunnelCount.add(FunnelCount.Event.VISIT, {"utm_source": "tiktok", "utm_campaign": "sfx"})
    FunnelCount.add(FunnelCount.Event.VISIT, {"utm_source": "youtube", "utm_campaign": ""})
    report = FunnelReport()
    assert row_for(report, "tiktok", "sfx")["visits"] == 1 and row_for(report, "youtube", "(none)")["visits"] == 1


def test_a_date_range_keeps_people_who_first_arrived_in_it():
    old = lead("ben@example.com")
    Lead.objects.filter(pk=old.pk).update(created_at=NOW - timedelta(days=100))
    make_trial("ben@example.com", NOW)
    lead("ann@example.com")
    report = FunnelReport(NOW - timedelta(days=30))
    assert row_for(report, "tiktok", "sfx")["leads"] == 1 and row_for(report, "tiktok", "sfx")["trials"] == 0


def test_totals_and_step_rates():
    lead("ben@example.com")
    lead("ann@example.com", confirmed=False)
    report = FunnelReport()
    total = {t["label"]: t for t in report.total(report.rows)}
    assert total["Leads"]["n"] == 2 and total["Confirmed email"]["rate"] == 50 and total["Visits"]["rate"] is None
    assert total["Leads"]["rate"] is None  # no visits counted to compare with


def test_trials_booked_from_the_app_per_nudge():
    make_trial("ben@example.com", NOW, utm_source="app", utm_campaign="session-end")
    make_trial("ann@example.com", NOW, utm_source="app", utm_campaign="session-end")
    make_trial("kai@example.com", NOW, utm_source="tiktok")
    assert FunnelReport().app_trials() == [{"utm_campaign": "session-end", "n": 2}]


def test_start_free_steps_are_listed_without_visits():
    FunnelCount.add(FunnelCount.Event.PICKED_DECKS)
    FunnelCount.add(FunnelCount.Event.VISIT)
    assert FunnelReport().start_steps() == [{"label": "Picked decks to start with", "n": 1}]
