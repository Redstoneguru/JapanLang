"""After a free trial: three follow-up emails (2 hours after it's marked attended, or a day
after an unmarked trial; then 3 days, 10 days) that stop once the
prospect moves on, a no-show email, and a private page to pick a first lesson.

The clock is fixed at Monday 1 March 2027, 09:00 in Los Angeles. Open hours are
Monday–Friday 16:00–20:00; lessons are 60 minutes with 24 hours' notice.
"""

from datetime import datetime, time, timedelta
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client
from django.urls import reverse

from scheduling.booking import BookingError, BookingService
from scheduling.followups import past_trial, suggested_times
from scheduling.models import BookingSettings, Lesson, Prospect, WeeklyAvailability
from scheduling.reminders import send_due
from scheduling.trials import TrialNotAllowed, check_email_may_book

User = get_user_model()
pytestmark = pytest.mark.django_db
LA = ZoneInfo("America/Los_Angeles")
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=LA)
TUESDAY_4PM = datetime(2027, 3, 2, 16, 0, tzinfo=LA)
FIRST, SECOND, THIRD, MISSED = (
    "Thanks for your trial lesson", "Ready for your first lesson?", "One last note about lessons",
    "Let's find another time for your free trial",
)


@pytest.fixture(autouse=True)
def fixed_clock(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    cache.clear()
    for weekday in range(5):
        WeeklyAvailability.objects.create(weekday=weekday, start_time=time(16), end_time=time(20))
    with patch("django.utils.timezone.now", return_value=NOW):
        yield


def had_trial(hours_ago=1, email="mia@example.com", zone="Europe/London", **prospect) -> Lesson:
    """A confirmed trial that ended `hours_ago` hours before NOW, marked attended unless a
    status is given."""
    end = NOW - timedelta(hours=hours_ago)
    prospect.setdefault("status", Prospect.Status.ATTENDED)
    person = Prospect.objects.create(name="Mia", email=email, time_zone=zone, **prospect)
    return Lesson.objects.create(start=end - timedelta(minutes=15), end=end, kind=Lesson.Kind.TRIAL, prospect=person)


def subjects(mailoutbox):
    return [m.subject for m in mailoutbox]


def followups(mailoutbox):
    return [s for s in subjects(mailoutbox) if s in (FIRST, SECOND, THIRD, MISSED)]


def run_sequence(trial, days=11):
    """Run the reminder job every 2 hours for `days` days after the trial."""
    for step in range(days * 12):
        send_due(trial.end + timedelta(hours=2 * step))


# ---------- the emails ----------
def test_three_follow_ups_go_out_once_each(mailoutbox):
    run_sequence(had_trial())
    assert subjects(mailoutbox) == [FIRST, SECOND, THIRD]


def test_the_day_3_email_waits_for_day_3(mailoutbox):
    trial = had_trial()
    send_due(trial.end + timedelta(hours=2))
    send_due(trial.end + timedelta(days=2, hours=23))
    assert subjects(mailoutbox) == [FIRST]


def test_ticking_pause_stops_the_rest(mailoutbox):
    trial = had_trial()
    send_due(trial.end + timedelta(hours=2))
    Prospect.objects.update(followups_paused=True)
    run_sequence(trial)
    assert subjects(mailoutbox) == [FIRST]


def test_booking_a_lesson_stops_the_rest(mailoutbox):
    trial = had_trial()
    send_due(trial.end + timedelta(hours=2))
    BookingService().book_first_lesson(trial, TUESDAY_4PM)
    run_sequence(trial)
    assert followups(mailoutbox) == [FIRST]


def test_a_no_show_gets_one_sorry_email_instead(mailoutbox):
    trial = had_trial(status=Prospect.Status.NO_SHOW)
    run_sequence(trial)
    assert subjects(mailoutbox) == [MISSED]
    assert reverse("trial_book") in mailoutbox[0].body


def test_the_follow_up_has_prices_times_the_link_and_the_recap(mailoutbox):
    trial = had_trial(recap="We read your first sentence in hiragana!")
    send_due(trial.end + timedelta(hours=2))
    body = mailoutbox[0].body
    assert "$50" in body and "$180" in body and "per 30 minutes" not in body
    assert reverse("first_lesson", args=[trial.manage_token]) in body
    assert "We read your first sentence in hiragana!" in body
    assert "Thank you for taking a trial lesson with me." in body


def test_the_follow_up_suggests_times_in_their_zone_on_a_12_hour_clock(mailoutbox):
    send_due(had_trial(zone="America/New_York").end + timedelta(hours=2))
    assert "Tuesday 2 March, 7:00 PM" in mailoutbox[0].body  # Tuesday 16:00 in LA


def test_the_follow_up_suggests_no_times_in_the_middle_of_their_night(mailoutbox):
    send_due(had_trial().end + timedelta(hours=2))  # every open time is midnight to 4 AM in London
    assert "For example" not in mailoutbox[0].body


def test_an_unmarked_trial_is_followed_up_a_day_later(mailoutbox):
    trial = had_trial(status=Prospect.Status.NEW)
    send_due(trial.end + timedelta(hours=23))
    assert subjects(mailoutbox) == []
    send_due(trial.end + timedelta(days=1))
    assert subjects(mailoutbox) == [FIRST]


def test_a_no_show_marked_hours_later_is_never_thanked(mailoutbox):
    trial = had_trial(status=Prospect.Status.NEW)
    send_due(trial.end + timedelta(hours=6))
    Prospect.objects.update(status=Prospect.Status.NO_SHOW)
    run_sequence(trial)
    assert subjects(mailoutbox) == [MISSED]


def test_the_follow_up_goes_out_without_a_recap(mailoutbox):
    send_due(had_trial().end + timedelta(hours=2))
    assert subjects(mailoutbox) == [FIRST] and "None" not in mailoutbox[0].body


def test_suggested_times_are_one_per_day_in_their_zone():
    times = suggested_times("Asia/Tokyo")
    assert len(times) == 3 and len({t.date() for t in times}) == 3
    assert all(t.tzinfo.key == "Asia/Tokyo" and 8 <= t.hour < 21 for t in times)


def test_suggested_times_skip_their_night():
    assert suggested_times("Europe/London") == []  # LA 16:00–20:00 is midnight to 4 AM there


# ---------- picking a first lesson ----------
def page(trial):
    return reverse("first_lesson", args=[trial.manage_token])


def test_the_page_opens_only_after_the_trial():
    upcoming = had_trial(hours_ago=-24)
    assert Client().get(page(upcoming)).status_code == 404
    assert Client().get(page(had_trial(email="leo@example.com"))).status_code == 200


def test_picking_a_time_books_a_lesson_and_emails_it(mailoutbox):
    trial = had_trial()
    response = Client().post(page(trial), {"start": TUESDAY_4PM.isoformat(), "time_zone": "Europe/Paris"})
    lesson = Lesson.objects.get(kind=Lesson.Kind.LESSON)
    assert response.status_code == 302 and lesson.prospect == trial.prospect and lesson.end == TUESDAY_4PM + timedelta(hours=1)
    assert "Your Japanese lesson is booked" in subjects(mailoutbox)
    assert "Your first lesson is booked" in Client().get(page(trial)).content.decode()


SIGNUP_SUBJECT = "Your next step: create your JapanLang account"


def test_a_first_lesson_emails_the_sign_up_link_once(mailoutbox):
    trial = had_trial()
    response = Client().post(page(trial), {"start": TUESDAY_4PM.isoformat()}, follow=True)
    Client().post(page(trial), {"start": (TUESDAY_4PM + timedelta(days=1)).isoformat()})
    assert subjects(mailoutbox).count(SIGNUP_SUBJECT) == 1
    assert "emailed you a link to create your account" in response.content.decode()
    trial.prospect.refresh_from_db()
    assert trial.prospect.signup_link_sent_at is not None


def test_no_sign_up_link_when_they_already_have_an_account(mailoutbox):
    User.objects.create_user("mia", email="mia@example.com", password="pw-12345-x", role="learner")
    Client().post(page(had_trial()), {"start": TUESDAY_4PM.isoformat()})
    assert SIGNUP_SUBJECT not in subjects(mailoutbox)


def test_signing_up_after_a_first_lesson_makes_them_a_student(mailoutbox):
    trial = had_trial()
    Client().post(page(trial), {"start": TUESDAY_4PM.isoformat()})
    learner = User.objects.create_user("mia", email="mia@example.com", password="pw-12345-x", role="learner")
    from accounts.student_accounts import join_if_invited
    learner.email_confirmed_at = NOW
    assert join_if_invited(learner) and learner.is_student


def test_picking_again_moves_the_lesson():
    trial = had_trial()
    Client().post(page(trial), {"start": TUESDAY_4PM.isoformat()})
    Client().post(page(trial), {"start": (TUESDAY_4PM + timedelta(days=1)).isoformat()})
    assert list(Lesson.objects.filter(kind=Lesson.Kind.LESSON).values_list("start", flat=True)) == [
        TUESDAY_4PM + timedelta(days=1)
    ]


def test_only_one_first_lesson_at_a_time():
    trial = had_trial()
    BookingService().book_first_lesson(trial, TUESDAY_4PM)
    with pytest.raises(BookingError):
        BookingService().book_first_lesson(trial, TUESDAY_4PM + timedelta(days=1))


def test_lesson_times_need_a_past_trials_link():
    url = reverse("api_slots") + "?kind=lesson"
    assert Client().get(url).status_code in (401, 403)
    assert Client().get(url + "&trial=nonsense").status_code in (401, 403)
    response = Client().get(url + f"&trial={had_trial().manage_token}")
    assert response.status_code == 200 and response.json()["minutes"] == 60


def test_students_get_their_account_instead():
    student = User.objects.create_user("mia", email="mia@example.com", password="pw-12345-x", role="student")
    assert past_trial(had_trial(student=student).manage_token) is None


# ---------- the tutor's side and booking rules ----------
def test_a_no_show_may_book_one_more_trial():
    config = BookingSettings.load()
    had_trial(status=Prospect.Status.NO_SHOW)
    check_email_may_book(config, "mia@example.com", NOW)  # no error
    had_trial(hours_ago=48, status=Prospect.Status.NO_SHOW)
    with pytest.raises(TrialNotAllowed):
        check_email_may_book(config, "mia@example.com", NOW)


def test_the_tutor_can_write_a_recap_and_pause():
    tutor = User.objects.create_user("sensei", password="pw-12345-x", role="tutor", email="sensei@example.com")
    trial = had_trial()
    c = Client()
    c.force_login(tutor)
    c.post(reverse("prospect_detail", args=[trial.prospect.pk]),
           {"status": "new", "notes": "", "recap": "Great start!", "followups_paused": "on"})
    trial.prospect.refresh_from_db()
    assert trial.prospect.recap == "Great start!" and trial.prospect.followups_paused


# ---------- a first lesson brings them into their account ----------
def test_a_first_lesson_makes_their_confirmed_account_a_student(mailoutbox):
    learner = User.objects.create_user("mia", email="mia@example.com", password="pw-12345-x", role="learner")
    learner.confirm_email()
    trial = had_trial()
    response = Client().post(page(trial), {"start": TUESDAY_4PM.isoformat()}, follow=True)
    learner.refresh_from_db()
    assert learner.is_student and Lesson.objects.get(kind=Lesson.Kind.LESSON).student == learner
    assert "in your account now" in response.content.decode()  # shown on the login page it ends at


def test_an_unconfirmed_account_is_not_made_a_student(mailoutbox):
    """Anyone can sign up with someone else's address: an unconfirmed account gets nothing."""
    squatter = User.objects.create_user("eve", email="mia@example.com", password="pw-12345-x", role="learner")
    Client().post(page(had_trial()), {"start": TUESDAY_4PM.isoformat()})
    squatter.refresh_from_db()
    assert squatter.is_learner and SIGNUP_SUBJECT not in subjects(mailoutbox)


def test_an_old_first_lesson_link_sends_a_student_to_their_lessons():
    student = User.objects.create_user("mia", email="mia@example.com", password="pw-12345-x", role="student")
    trial = had_trial(student=student)
    response = Client().get(page(trial))
    assert response.status_code == 302 and response.url == reverse("my_lessons")


def test_an_unknown_first_lesson_link_is_a_404():
    assert Client().get("/book/00000000-0000-0000-0000-000000000000/first-lesson/").status_code == 404
