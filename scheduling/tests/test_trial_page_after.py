"""The trial's page (the link in every trial email) after the trial (F26), and the reminder
promise on it (F31). Clock: Monday 1 March 2027, 09:00 in Los Angeles."""

from datetime import datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.test import Client
from django.urls import reverse

from scheduling.models import BookingSettings, Lesson, Prospect

pytestmark = pytest.mark.django_db
LA = ZoneInfo("America/Los_Angeles")
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=LA)


@pytest.fixture(autouse=True)
def fixed_clock(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    BookingSettings.objects.update_or_create(pk=1, defaults={"time_zone": "America/Los_Angeles"})
    with patch("django.utils.timezone.now", return_value=NOW):
        yield


def trial(start, booked=None, **prospect):
    person = Prospect.objects.create(name="Mia", email="mia@example.com", **prospect)
    lesson = Lesson.objects.create(prospect=person, kind=Lesson.Kind.TRIAL, start=start,
                                   end=start + timedelta(minutes=15), meeting_link="https://meet.example.com/x")
    Lesson.objects.filter(pk=lesson.pk).update(created_at=booked or start - timedelta(days=7))
    return lesson


def page(lesson):
    return Client().get(reverse("trial_manage", args=[lesson.manage_token])).content.decode()


def test_after_the_trial_the_page_offers_a_first_lesson():
    lesson = trial(NOW - timedelta(days=1))
    html = page(lesson)
    assert reverse("first_lesson", args=[lesson.manage_token]) in html and "Your free trial is over" in html


def test_after_the_trial_it_no_longer_talks_as_if_it_is_coming_up():
    html = page(trial(NOW - timedelta(days=1)))
    for upcoming in ("can't be changed online", "Reminders.", "Join meeting", "Add to my calendar"):
        assert upcoming not in html


def test_someone_who_missed_it_is_offered_another_time():
    html = page(trial(NOW - timedelta(days=1), status=Prospect.Status.NO_SHOW))
    assert "Sorry we missed each other" in html and reverse("trial_book") in html


def test_an_upcoming_trial_is_unchanged():
    html = page(trial(NOW + timedelta(days=3)))
    assert "Join meeting" in html and "Your free trial is over" not in html


def test_a_trial_booked_two_days_ahead_promises_the_48_hour_reminder():
    assert "about 48 hours before" in page(trial(NOW + timedelta(days=3)))


def test_a_trial_booked_inside_48_hours_does_not():
    html = page(trial(NOW + timedelta(days=1, hours=2), booked=NOW))
    assert "about 48 hours before" not in html and "an hour before" in html


# ---------- F36: the first-lesson page after a first lesson ----------
def first_lesson_page(trial_lesson):
    return Client().get(reverse("first_lesson", args=[trial_lesson.manage_token])).content.decode()


def test_before_any_lesson_it_asks_for_the_first():
    assert "Pick your first lesson" in first_lesson_page(trial(NOW - timedelta(days=3)))


def test_after_a_lesson_it_asks_for_the_next():
    past_trial = trial(NOW - timedelta(days=10))
    start = NOW - timedelta(days=3)
    Lesson.objects.create(prospect=past_trial.prospect, kind=Lesson.Kind.LESSON, start=start, end=start + timedelta(hours=1))
    html = first_lesson_page(past_trial)
    assert "Book your next lesson" in html and "Pick your first lesson" not in html
