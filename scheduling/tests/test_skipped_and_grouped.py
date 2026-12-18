"""Cancelling the lessons in time off sends each person one email (F20), and weekly lessons
left out for a clash or time off are named to the tutor and the student (F19).
Clock: Monday 1 March 2027, 09:00 in Los Angeles."""

from datetime import date, datetime, time, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse

from scheduling.group_cancellation import by_attendee
from scheduling.models import BookingSettings, Lesson, LessonSeries, Prospect, TimeOff
from scheduling.time_off import clash_warning

User = get_user_model()
pytestmark = pytest.mark.django_db
LA = ZoneInfo("America/Los_Angeles")
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=LA)


@pytest.fixture(autouse=True)
def fixed_clock(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    BookingSettings.objects.update_or_create(pk=1, defaults={"time_zone": "America/Los_Angeles"})
    with patch("django.utils.timezone.now", return_value=NOW):
        yield


@pytest.fixture
def tutor():
    return User.objects.create_user("sensei", email="sensei@example.com", password="pw", role=User.Role.TUTOR)


@pytest.fixture
def kai():
    return User.objects.create_user("kai", email="kai@example.com", password="pw", role=User.Role.STUDENT,
                                    display_name="Kai")


def as_user(user):
    client = Client()
    client.force_login(user)
    return client


def lesson_at(student, day, hour=16, **extra):
    start = datetime(2027, 3, day, hour, tzinfo=LA)
    return Lesson.objects.create(start=start, end=start + timedelta(hours=1), student=student, **extra)


def three_weeks_off():
    return TimeOff.objects.create(start=datetime(2027, 3, 2, tzinfo=LA), end=datetime(2027, 3, 23, tzinfo=LA))


# ---------- F20 ----------
def test_three_cancelled_lessons_make_one_email(tutor, kai, mailoutbox):
    for day in (3, 10, 17):
        lesson_at(kai, day)
    as_user(tutor).post(reverse("time_off_cancel_clashes", args=[three_weeks_off().pk]))
    to_kai = [m for m in mailoutbox if m.to == ["kai@example.com"]]
    assert len(to_kai) == 1 and to_kai[0].subject == "Some of your Japanese lessons are cancelled"
    assert all(day in to_kai[0].body for day in ("3 March", "10 March", "17 March"))


def test_the_email_removes_every_lesson_from_their_calendar(tutor, kai, mailoutbox):
    for day in (3, 10):
        lesson_at(kai, day)
    as_user(tutor).post(reverse("time_off_cancel_clashes", args=[three_weeks_off().pk]))
    ics = next(a for a in mailoutbox[0].attachments if a[0] == "lessons.ics")[1]
    assert "METHOD:CANCEL" in ics and ics.count("BEGIN:VEVENT") == 2


def test_one_lesson_gets_the_usual_email(tutor, kai, mailoutbox):
    lesson_at(kai, 3)
    as_user(tutor).post(reverse("time_off_cancel_clashes", args=[three_weeks_off().pk]))
    assert [m.subject for m in mailoutbox] == ["Your Japanese lesson is cancelled"]


def test_lessons_are_grouped_per_person(kai):
    mia = Prospect.objects.create(name="Mia", email="Mia@example.com")
    lessons = [lesson_at(kai, 3), lesson_at(None, 4, prospect=mia), lesson_at(kai, 10, hour=17)]
    assert [len(group) for group in by_attendee(lessons)] == [2, 1]


# ---------- F19 ----------
def add_series(tutor, kai, weekday=1):
    data = {"student": kai.pk, "weekday": weekday, "start_time": "17:00", "starts_on": "2027-03-01"}
    return as_user(tutor).post(reverse("series_add"), data, follow=True).content.decode()


def test_a_week_left_out_is_named_to_the_tutor(tutor, kai):
    TimeOff.objects.create(start=datetime(2027, 3, 9, tzinfo=LA), end=datetime(2027, 3, 10, tzinfo=LA))
    page = add_series(tutor, kai)
    assert "Not added, because of another lesson or time off: Tue 9 Mar." in page


def test_and_to_the_student(tutor, kai, mailoutbox):
    TimeOff.objects.create(start=datetime(2027, 3, 9, tzinfo=LA), end=datetime(2027, 3, 10, tzinfo=LA))
    add_series(tutor, kai)
    email = next(m for m in mailoutbox if m.subject == "Your weekly Japanese lessons")
    assert "There's no lesson on these weeks" in email.body and "Tuesday 9 March" in email.body


def test_nothing_left_out_says_nothing(tutor, kai, mailoutbox):
    assert "Not added" not in add_series(tutor, kai)
    assert "no lesson on these weeks" not in mailoutbox[0].body


def test_time_off_beyond_the_created_weeks_warns_about_weekly_lessons(kai):
    LessonSeries.objects.create(student=kai, weekday=1, start_time=time(17), starts_on=date(2027, 3, 1))
    block = TimeOff.objects.create(start=datetime(2027, 6, 1, tzinfo=LA), end=datetime(2027, 6, 2, tzinfo=LA))
    assert "won't be added" in clash_warning(block) and "Kai on Tue 1 Jun" in clash_warning(block)


def test_weeks_already_created_are_ordinary_clashes(kai):
    series = LessonSeries.objects.create(student=kai, weekday=1, start_time=time(17), starts_on=date(2027, 3, 1))
    lesson_at(kai, 2, hour=17, series=series, occurrence=date(2027, 3, 2))
    block = TimeOff.objects.create(start=datetime(2027, 3, 2, tzinfo=LA), end=datetime(2027, 3, 3, tzinfo=LA))
    warning = clash_warning(block)
    assert "already booked" in warning and "won't be added" not in warning
