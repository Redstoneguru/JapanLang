"""Small fixes from the calendar review: one-line names (F11) and the trial cancel page inside
the notice period (F14). Clock: Monday 1 March 2027, 09:00 in Los Angeles."""

from datetime import datetime, time, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.template.loader import render_to_string
from django.test import Client
from django.utils.html import escape
from django.urls import reverse

from config import bot_check
from scheduling.emails import LessonMailer
from scheduling.forms import TrialBookingForm
from scheduling.models import BookingSettings, Lesson, Prospect, WeeklyAvailability
from scheduling.views_public import TRY_LATER
from scheduling.views_tutor import lessons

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


def trial(start, name="Mia", status=Lesson.Status.SCHEDULED):
    prospect = Prospect.objects.create(name=name, email="mia@example.com")
    return Lesson.objects.create(prospect=prospect, kind=Lesson.Kind.TRIAL, start=start, status=status,
                                 end=start + timedelta(minutes=15), hold_until=NOW + timedelta(minutes=30))


# ---------- F11 ----------
def test_a_name_with_a_line_break_becomes_one_line():
    WeeklyAvailability.objects.create(weekday=3, start_time=time(16), end_time=time(20))
    data = {"start": datetime(2027, 3, 4, 16, tzinfo=LA).isoformat(), "name": "Mia\r\nTanaka",
            "email": "mia@example.com"}
    form = TrialBookingForm(data)
    assert form.is_valid(), form.errors
    assert form.cleaned_data["name"] == "Mia Tanaka"


def test_the_tutor_still_hears_about_an_old_name_with_a_line_break(mailoutbox):
    User.objects.create_user("sensei", email="sensei@example.com", password="pw", role=User.Role.TUTOR)
    LessonMailer(trial(NOW + timedelta(days=3), name="Mia\nTest")).send("booked")
    assert any("Mia Test" in m.subject for m in mailoutbox if m.to == ["sensei@example.com"])


# ---------- F14 ----------
def cancel_page(lesson):
    return Client().get(reverse("trial_cancel", args=[lesson.manage_token]))


def test_inside_the_notice_period_the_cancel_page_goes_back_to_the_trial():
    lesson = trial(NOW + timedelta(hours=5))
    assert cancel_page(lesson)["Location"] == reverse("trial_manage", args=[lesson.manage_token])


def test_a_cancelled_trial_has_no_cancel_button():
    lesson = trial(NOW + timedelta(days=3), status=Lesson.Status.CANCELLED)
    assert cancel_page(lesson).status_code == 302


def test_an_unconfirmed_trial_can_always_be_cancelled():
    assert cancel_page(trial(NOW + timedelta(hours=5), status=Lesson.Status.PENDING)).status_code == 200


def test_a_trial_far_enough_ahead_shows_the_question():
    assert cancel_page(trial(NOW + timedelta(days=3))).status_code == 200


# ---------- F12 ----------
def test_the_tutor_can_replace_a_leaked_feed_address():
    tutor = User.objects.create_user("sensei", email="sensei@example.com", password="pw", role=User.Role.TUTOR)
    old = BookingSettings.load().feed_token
    client = Client()
    client.force_login(tutor)
    client.post(reverse("tutor_feed_reset"))
    new = BookingSettings.load().feed_token
    assert new != old
    assert client.get(reverse("tutor_feed", args=[old])).status_code == 404
    assert client.get(reverse("tutor_feed", args=[new])).status_code == 200


def test_only_the_tutor_can_replace_it():
    student = User.objects.create_user("aiko", email="aiko@example.com", password="pw", role=User.Role.STUDENT)
    old = BookingSettings.load().feed_token
    client = Client()
    client.force_login(student)
    client.post(reverse("tutor_feed_reset"))
    assert BookingSettings.load().feed_token == old


# ---------- F10 ----------
def drag(lesson, start):
    tutor = User.objects.create_user("sensei", email="sensei@example.com", password="pw", role=User.Role.TUTOR)
    client = Client()
    client.force_login(tutor)
    url = reverse("api_tutor_move", args=[lesson.pk])
    return client.post(url, {"start": start.isoformat()}, content_type="application/json")


def test_a_lesson_cannot_be_dragged_into_the_past(mailoutbox):
    lesson = trial(NOW + timedelta(days=3))
    assert drag(lesson, NOW - timedelta(days=3)).status_code == 409
    lesson.refresh_from_db()
    assert lesson.start == NOW + timedelta(days=3) and mailoutbox == []


def test_a_lesson_that_is_over_cannot_be_dragged(mailoutbox):
    lesson = trial(NOW - timedelta(days=1))
    assert drag(lesson, NOW + timedelta(days=2)).status_code == 409 and mailoutbox == []


def test_a_future_lesson_can_still_be_dragged(mailoutbox):
    assert drag(trial(NOW + timedelta(days=3)), NOW + timedelta(days=4)).status_code == 200


# ---------- F31 ----------
def test_clashing_times_in_time_off_have_no_stray_space():
    html = render_to_string("scheduling/_time.html", {"start": NOW})
    assert not html.endswith("\n")


def test_the_tutor_messages_count_lessons_in_words():
    assert (lessons(1), lessons(3, "future ")) == ("1 lesson", "3 future lessons")


# ---------- F35 ----------
def book_as(learner, impersonating: bool):
    WeeklyAvailability.objects.create(weekday=3, start_time=time(16), end_time=time(20))
    client = Client()
    client.force_login(learner)
    if impersonating:
        session = client.session
        session["impersonator_id"] = 1
        session.save()
    data = {"start": datetime(2027, 3, 4, 16, tzinfo=LA).isoformat(), "name": "Mia", "email": learner.email,
            "time_zone": "Asia/Tokyo"}
    client.post(reverse("trial_book"), data)
    return Prospect.objects.get(email=learner.email)


@pytest.fixture
def learner():
    return User.objects.create_user("mia", email="mia@example.com", password="pw", role=User.Role.LEARNER)


def test_viewing_as_a_learner_does_not_save_the_tutors_zone(learner):
    assert book_as(learner, impersonating=True).time_zone == ""


def test_the_learner_booking_themselves_saves_their_zone(learner):
    assert book_as(learner, impersonating=False).time_zone == "Asia/Tokyo"


# ---------- a failed bot check says what to do ----------
def try_booking(**extra):
    WeeklyAvailability.objects.create(weekday=3, start_time=time(16), end_time=time(20))
    data = {"start": datetime(2027, 3, 4, 16, tzinfo=LA).isoformat(), "name": "Mia", "email": "mia@example.com",
            "time_zone": "UTC", bot_check.TOKEN_FIELD: "token", **extra}
    return Client().post(reverse("trial_book"), data).content.decode()


@pytest.fixture
def check_on(settings):
    settings.TURNSTILE_SITE_KEY, settings.TURNSTILE_SECRET_KEY = "site", "secret"


def test_a_failed_bot_check_asks_them_to_tick_the_box(check_on):
    with patch.object(bot_check, "_ask_cloudflare", return_value=False):
        html = try_booking()
    assert escape(bot_check.FAILED) in html and not Lesson.objects.exists()


def test_the_spam_trap_stays_vague(check_on):
    with patch.object(bot_check, "_ask_cloudflare", return_value=True):
        html = try_booking(website="http://spam.example")
    assert escape(TRY_LATER) in html and escape(bot_check.FAILED) not in html


def test_a_passed_check_books(check_on):
    with patch.object(bot_check, "_ask_cloudflare", return_value=True):
        try_booking()
    assert Lesson.objects.filter(status=Lesson.Status.PENDING).exists()
