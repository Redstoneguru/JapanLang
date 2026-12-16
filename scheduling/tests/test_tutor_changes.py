"""When the tutor changes the calendar: series start/stop emails, time-off clashes, and
deleting prospects. The clock is fixed at Monday 1 March 2027, 09:00 in Los Angeles."""

from datetime import date, datetime, time, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse

from leads.models import Lead
from scheduling.models import BookingSettings, Lesson, LessonSeries, Prospect, TimeOff, WeeklyAvailability
from scheduling.series import SeriesExtender

User = get_user_model()
pytestmark = pytest.mark.django_db
LA = ZoneInfo("America/Los_Angeles")
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=LA)


@pytest.fixture(autouse=True)
def fixed_clock(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    BookingSettings.objects.update_or_create(pk=1, defaults={"time_zone": "America/Los_Angeles"})
    for weekday in range(5):
        WeeklyAvailability.objects.create(weekday=weekday, start_time=time(16), end_time=time(20))
    with patch("django.utils.timezone.now", return_value=NOW):
        yield


@pytest.fixture
def tutor():
    return User.objects.create_user("sensei", email="sensei@example.com", password="pw", role=User.Role.TUTOR)


@pytest.fixture
def kai():
    return User.objects.create_user("kai", email="kai@example.com", password="pw", role=User.Role.STUDENT,
                                    display_name="Kai", time_zone="Europe/London")


def as_user(user):
    client = Client()
    client.force_login(user)
    return client


def series_for(student, **extra):
    return LessonSeries.objects.create(student=student, weekday=1, start_time=time(17), starts_on=date(2027, 3, 1), **extra)


# ---------- U9 / U8: series emails ----------
def test_starting_weekly_lessons_emails_the_student(tutor, kai, mailoutbox):
    data = {"student": kai.pk, "weekday": 1, "start_time": "17:00", "starts_on": "2027-03-01"}
    as_user(tutor).post(reverse("series_add"), data)
    email = next(m for m in mailoutbox if m.subject == "Your weekly Japanese lessons")
    assert email.to == ["kai@example.com"] and "Wednesday 3 March, 1:00 AM" in email.body  # Tue 17:00 LA, in London


def test_stopping_weekly_lessons_emails_the_cancelled_dates(tutor, kai, mailoutbox):
    series = series_for(kai)
    SeriesExtender(BookingSettings.load(), NOW).extend(series)
    as_user(tutor).post(reverse("series_stop", args=[series.pk]))
    email = next(m for m in mailoutbox if m.subject == "Your weekly lessons have stopped")
    assert "Wednesday 3 March, 1:00 AM" in email.body and Lesson.objects.scheduled().count() == 0


def test_no_stop_email_when_nothing_was_cancelled(tutor, kai, mailoutbox):
    series = series_for(kai)
    as_user(tutor).post(reverse("series_stop", args=[series.pk]))
    assert mailoutbox == []


# ---------- U10: time off ----------
def lesson_at(student, start):
    return Lesson.objects.create(start=start, end=start + timedelta(hours=1), student=student)


def test_adding_time_off_over_a_lesson_warns_and_lists_it(tutor, kai):
    lesson_at(kai, datetime(2027, 3, 3, 16, tzinfo=LA))
    client = as_user(tutor)
    response = client.post(reverse("time_off_add"), {"start": "2027-03-03T00:00", "end": "2027-03-04T00:00"}, follow=True)
    page = response.content.decode()
    assert "already booked in this time off" in page and "Cancel them and email the students" in page


def test_cancelling_clashes_cancels_and_emails(tutor, kai, mailoutbox):
    lesson = lesson_at(kai, datetime(2027, 3, 3, 16, tzinfo=LA))
    block = TimeOff.objects.create(start=datetime(2027, 3, 3, tzinfo=LA), end=datetime(2027, 3, 4, tzinfo=LA))
    as_user(tutor).post(reverse("time_off_cancel_clashes", args=[block.pk]))
    lesson.refresh_from_db()
    assert lesson.status == Lesson.Status.CANCELLED and any("kai@example.com" in m.to for m in mailoutbox)


def test_weekly_lessons_skip_time_off(kai):
    TimeOff.objects.create(start=datetime(2027, 3, 9, tzinfo=LA), end=datetime(2027, 3, 10, tzinfo=LA))
    series = series_for(kai)
    SeriesExtender(BookingSettings.load(), NOW).extend(series)
    days = [timezone_day(lesson.start) for lesson in series.lessons.all()]
    assert date(2027, 3, 2) in days and date(2027, 3, 9) not in days


def timezone_day(moment):
    return moment.astimezone(LA).date()


# ---------- U20: deleting a prospect ----------
def prospect_with_trial(start):
    person = Prospect.objects.create(name="Mia", email="mia@example.com")
    Lesson.objects.create(start=start, end=start + timedelta(minutes=15), kind=Lesson.Kind.TRIAL, prospect=person)
    return person


def test_tutor_deletes_a_prospect_and_their_guide_requests(tutor):
    person = prospect_with_trial(NOW - timedelta(days=3))
    Lead.objects.create(email="mia@example.com", first_name="Mia", guide="manga-sound-effects")
    response = as_user(tutor).post(reverse("prospect_delete", args=[person.pk]))
    assert response.status_code == 302
    assert not Prospect.objects.exists() and not Lesson.objects.exists() and not Lead.objects.exists()


def test_a_prospect_with_a_trial_coming_up_isnt_deleted(tutor):
    person = prospect_with_trial(NOW + timedelta(days=2))
    as_user(tutor).post(reverse("prospect_delete", args=[person.pk]))
    assert Prospect.objects.filter(pk=person.pk).exists()


def test_only_the_tutor_can_delete_prospects(kai):
    person = prospect_with_trial(NOW - timedelta(days=3))
    as_user(kai).post(reverse("prospect_delete", args=[person.pk]))
    assert Prospect.objects.filter(pk=person.pk).exists()
