"""Timed emails: one that fails is tried again next run (F17), and "starts in about an hour"
isn't sent about a lesson booked or moved less than an hour ahead (F21)."""

from datetime import datetime, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.core.mail import EmailMessage

from scheduling.booking import BookingService
from scheduling.emails import LessonMailer
from scheduling.models import BookingSettings, Lesson
from scheduling.reminders import hour_before, send_due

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
def aiko():
    return User.objects.create_user("aiko", email="aiko@example.com", password="pw", role=User.Role.STUDENT)


def lesson_at(student, start, booked=None):
    lesson = Lesson.objects.create(student=student, start=start, end=start + timedelta(hours=1))
    Lesson.objects.filter(pk=lesson.pk).update(created_at=booked or start - timedelta(days=7))
    return lesson


def failing_send(self, *args, **kwargs):
    raise ConnectionError("mail service down")


# ---------- F17 ----------
def test_a_reminder_that_failed_is_not_marked_sent(aiko):
    lesson = lesson_at(aiko, NOW + timedelta(minutes=50))
    with patch.object(EmailMessage, "send", failing_send):
        assert send_due(NOW)["soon"] == 0
    lesson.refresh_from_db()
    assert lesson.soon_reminder_sent_at is None


def test_it_is_sent_on_the_next_run(aiko, mailoutbox):
    lesson = lesson_at(aiko, NOW + timedelta(minutes=50))
    with patch.object(EmailMessage, "send", failing_send):
        send_due(NOW)
    assert send_due(NOW)["soon"] == 1
    lesson.refresh_from_db()
    assert lesson.soon_reminder_sent_at == NOW and len(mailoutbox) == 1


def test_one_failure_does_not_hold_back_the_others(aiko):
    ben = User.objects.create_user("ben", email="ben@example.com", password="pw", role=User.Role.STUDENT)
    lesson_at(aiko, NOW + timedelta(minutes=50))
    lesson_at(ben, NOW + timedelta(minutes=55))
    real = EmailMessage.send

    def fail_for_aiko(msg, *args, **kwargs):
        return failing_send(msg) if msg.to == ["aiko@example.com"] else real(msg, *args, **kwargs)
    with patch.object(EmailMessage, "send", fail_for_aiko):
        assert send_due(NOW)["soon"] == 1


def test_the_mailer_says_whether_everything_went(aiko):
    lesson = lesson_at(aiko, NOW + timedelta(days=3))
    assert LessonMailer(lesson).send("reminder", notify_tutor=False) is True
    with patch.object(EmailMessage, "send", failing_send):
        assert LessonMailer(lesson).send("reminder", notify_tutor=False) is False


# ---------- F21 ----------
def test_a_lesson_booked_ten_minutes_ahead_gets_no_hour_reminder(aiko):
    lesson_at(aiko, NOW + timedelta(minutes=10), booked=NOW)
    assert list(hour_before(NOW)) == []


def test_a_lesson_booked_earlier_still_gets_it(aiko):
    lesson = lesson_at(aiko, NOW + timedelta(minutes=50), booked=NOW - timedelta(hours=3))
    assert list(hour_before(NOW)) == [lesson]


def test_a_lesson_moved_to_within_the_hour_gets_no_hour_reminder(aiko):
    lesson = lesson_at(aiko, NOW + timedelta(days=3))
    BookingService(NOW).tutor_move(lesson, NOW + timedelta(minutes=30))
    assert list(hour_before(NOW)) == []
