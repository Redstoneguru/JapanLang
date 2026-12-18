"""The tutor's lesson page: what an edit tells the student (F24), no edits to cancelled or
unconfirmed lessons (F4), and fresh reminders after a move. Clock: Mon 1 March 2027, 09:00 LA."""

from datetime import datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from scheduling.lesson_edits import LessonEditNotifier, LessonSnapshot
from scheduling.models import BookingSettings, Lesson, Prospect

User = get_user_model()
pytestmark = pytest.mark.django_db
LA = ZoneInfo("America/Los_Angeles")
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=LA)
START = datetime(2027, 3, 4, 10, tzinfo=LA)
LINK = "https://meet.example.com/abc"


@pytest.fixture(autouse=True)
def fixed_clock(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    BookingSettings.objects.update_or_create(pk=1, defaults={"time_zone": "America/Los_Angeles"})
    with patch("django.utils.timezone.now", return_value=NOW):
        yield


def person(name):
    return User.objects.create_user(name, email=f"{name}@example.com", password="pw", role=User.Role.STUDENT)


@pytest.fixture
def tutor():
    return User.objects.create_user("sensei", email="sensei@example.com", password="pw", role=User.Role.TUTOR)


@pytest.fixture
def aiko():
    return person("aiko")


@pytest.fixture
def lesson(aiko):
    return Lesson.objects.create(student=aiko, start=START, end=START + timedelta(hours=1), meeting_link=LINK)


def edit(tutor, lesson, **changes):
    data = {"student": lesson.student_id or "", "start": "2027-03-04T10:00", "minutes": 60, "meeting_link": LINK}
    client = Client()
    client.force_login(tutor)
    return client.post(f"/calendar/lessons/{lesson.pk}/", {**data, **changes})


def sent(mailoutbox):
    return [(m.to[0], m.subject) for m in mailoutbox]


# ---------- F24: what the student hears ----------
def test_a_new_meeting_link_is_emailed(tutor, lesson, mailoutbox):
    edit(tutor, lesson, meeting_link="https://meet.example.com/new")
    assert sent(mailoutbox) == [("aiko@example.com", "Your Japanese lesson details have changed")]
    assert "https://meet.example.com/new" in mailoutbox[0].body


def test_a_new_length_is_emailed(tutor, lesson, mailoutbox):
    edit(tutor, lesson, minutes=90)
    assert sent(mailoutbox) == [("aiko@example.com", "Your Japanese lesson details have changed")]


def test_a_new_time_is_still_a_move(tutor, lesson, mailoutbox):
    edit(tutor, lesson, start="2027-03-04T12:00", meeting_link="https://meet.example.com/new")
    assert sent(mailoutbox) == [("aiko@example.com", "Your Japanese lesson has moved")]


def test_saving_only_notes_emails_nobody(tutor, lesson, mailoutbox):
    edit(tutor, lesson, tutor_notes="Bring the kanji list")
    assert mailoutbox == []


def test_giving_the_lesson_to_another_student_tells_both(tutor, lesson, mailoutbox):
    ben = person("ben")
    edit(tutor, lesson, student=ben.pk)
    assert sent(mailoutbox) == [("aiko@example.com", "Your Japanese lesson is cancelled"),
                                ("ben@example.com", "Your Japanese lesson is booked")]


def test_the_first_student_is_told_the_time_they_had(tutor, lesson, mailoutbox):
    edit(tutor, lesson, student=person("ben").pk, start="2027-03-04T14:00")
    assert "10:00 AM" in mailoutbox[0].body and "2:00 PM" in mailoutbox[1].body


def test_the_notifier_knows_each_kind_of_change(lesson):
    before = LessonSnapshot.of(lesson)
    lesson.end += timedelta(minutes=15)
    assert LessonEditNotifier(lesson, before).event() == "updated"
    lesson.start += timedelta(hours=1)
    assert LessonEditNotifier(lesson, before).event() == "changed"


# ---------- F4: only booked lessons can be edited ----------
def test_a_cancelled_lesson_cannot_be_moved(tutor, lesson, mailoutbox):
    Lesson.objects.filter(pk=lesson.pk).update(status=Lesson.Status.CANCELLED)
    edit(tutor, lesson, start="2027-03-05T10:00")
    lesson.refresh_from_db()
    assert lesson.start == START and mailoutbox == []


def test_an_unconfirmed_trial_cannot_be_moved(tutor, mailoutbox):
    trial = Lesson.objects.create(prospect=Prospect.objects.create(name="Mia", email="mia@example.com"),
                                  kind=Lesson.Kind.TRIAL, status=Lesson.Status.PENDING, start=START,
                                  end=START + timedelta(minutes=15), hold_until=NOW + timedelta(minutes=30))
    edit(tutor, trial, start="2027-03-05T10:00", minutes=15)
    trial.refresh_from_db()
    assert trial.start == START and mailoutbox == []


def test_the_page_of_a_cancelled_lesson_has_no_save_button(tutor, lesson):
    Lesson.objects.filter(pk=lesson.pk).update(status=Lesson.Status.CANCELLED)
    client = Client()
    client.force_login(tutor)
    page = client.get(f"/calendar/lessons/{lesson.pk}/").content.decode()
    assert ">Save<" not in page and "add a new lesson" in page


# ---------- reminders after a move on the lesson page ----------
def test_moving_a_lesson_later_lets_its_reminders_go_out_again(tutor, lesson):
    Lesson.objects.filter(pk=lesson.pk).update(reminder_sent_at=NOW, soon_reminder_sent_at=NOW)
    edit(tutor, lesson, start="2027-03-10T10:00")
    lesson.refresh_from_db()
    assert (lesson.reminder_sent_at, lesson.soon_reminder_sent_at) == (None, None)
