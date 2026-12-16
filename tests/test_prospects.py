"""Free-trial fixes: email confirmation, who may book, trial times and weekly limits,
one record per prospect, the Prospects page, timed emails, invitations and clean-up.

The clock is fixed at Monday 1 March 2027, 09:00 in Los Angeles. Open hours are
Monday–Friday 16:00–20:00. Trials are 15 minutes with 24 hours' notice.
"""

from datetime import datetime, time, timedelta
from io import StringIO
from unittest.mock import patch
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.core.management import call_command
from django.test import Client

from scheduling.availability import SlotFinder
from scheduling.booking import BookingError, BookingService
from scheduling.email_preview import all_previews
from scheduling.emails import LessonMailer
from scheduling.models import BookingSettings, Lesson, Prospect, WeeklyAvailability
from scheduling.prospects import discard_unconfirmed, merge_with_earlier
from scheduling.reminders import send_due
from scheduling.trials import confirm_url

User = get_user_model()
pytestmark = pytest.mark.django_db
LA = ZoneInfo("America/Los_Angeles")
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=LA)


def at(day: int, hour: int, minute: int = 0) -> datetime:
    return datetime(2027, 3, day, hour, minute, tzinfo=LA)


@pytest.fixture(autouse=True)
def fixed_clock(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    cache.clear()
    with patch("django.utils.timezone.now", return_value=NOW):
        yield


@pytest.fixture
def hours():
    for weekday in range(5):
        WeeklyAvailability.objects.create(weekday=weekday, start_time=time(16), end_time=time(20))


@pytest.fixture
def tutor():
    return User.objects.create_user("sensei", password="pw-12345-x", role="tutor", email="sensei@example.com")


def client_for(user=None):
    c = Client()
    if user:
        c.force_login(user)
    return c


def details(**extra):
    return {"name": "Mia", "email": "mia@example.com", "message": "", "time_zone": "Europe/London", **extra}


def book(start, now=NOW, **extra):
    return BookingService(now=now).book_trial(start, details(**extra))


def confirmed(start, now=NOW, **extra):
    return BookingService(now=now).confirm_trial(book(start, now, **extra))


def trial_slots(now=NOW):
    return SlotFinder(now=now).slots(15, kind=Lesson.Kind.TRIAL)


def link_path(message, marker) -> str:
    return urlsplit(next(w for w in message.body.split() if marker in w)).path


# ---------- 1. email confirmation ----------
def test_a_held_trial_blocks_its_time_until_the_hold_runs_out(hours):
    lesson = book(at(2, 16))
    assert lesson.is_pending and at(2, 16) not in trial_slots()
    assert at(2, 16) in trial_slots(now=NOW + timedelta(minutes=31))


def test_unconfirmed_trials_stay_off_the_tutors_calendar(hours, tutor):
    book(at(2, 16))
    events = client_for(tutor).get("/api/schedule/events/?start=2027-03-01T00:00:00Z&end=2027-03-08T00:00:00Z")
    assert not [e for e in events.json() if "lesson-event" in e.get("className", "")]


def test_late_confirmation_works_if_the_time_is_still_free(hours):
    lesson = book(at(2, 16))
    BookingService(now=NOW + timedelta(hours=3)).confirm_trial(lesson)
    assert lesson.is_scheduled and lesson.hold_until is None


def test_late_confirmation_fails_if_someone_else_took_the_time(hours):
    lesson = book(at(2, 16))
    later = NOW + timedelta(hours=1)
    confirmed(at(2, 16), now=later, email="ben@example.com", name="Ben")
    with pytest.raises(BookingError, match="isn't available"):
        BookingService(now=later).confirm_trial(lesson)


def test_the_link_page_confirms_itself_but_a_plain_fetch_does_not(hours, mailoutbox):
    """The page submits its own form with a script; link checkers don't run scripts."""
    client_for().post("/book/", {"start": at(2, 16).isoformat(), "name": "Mia", "email": "mia@example.com"})
    path = link_path(mailoutbox[0], "/book/confirm/")
    page = client_for().get(path).content.decode()
    assert "data-auto-submit" in page and "auto_submit.js" in page and "Confirm my trial" in page
    assert Lesson.objects.get().is_pending
    client_for().post(path)
    assert Lesson.objects.get().is_scheduled


def test_confirming_a_trial_confirms_the_logged_in_account_with_that_email(hours, mailoutbox):
    learner = User.objects.create_user("mia", email="MIA@example.com", password="pw", role=User.Role.LEARNER)
    client_for().post("/book/", {"start": at(2, 16).isoformat(), "name": "Mia", "email": "mia@example.com"})
    client_for(learner).post(link_path(mailoutbox[0], "/book/confirm/"))
    learner.refresh_from_db()
    assert learner.email_confirmed


def test_confirming_a_trial_never_confirms_someone_elses_account(hours, mailoutbox):
    """Someone signed up with Mia's address. Mia confirming her trial must not confirm their account."""
    squatter = User.objects.create_user("eve", email="mia@example.com", password="pw", role=User.Role.LEARNER)
    client_for().post("/book/", {"start": at(2, 16).isoformat(), "name": "Mia", "email": "mia@example.com"})
    client_for().post(link_path(mailoutbox[0], "/book/confirm/"))
    squatter.refresh_from_db()
    assert not squatter.email_confirmed


def test_a_booking_keeps_the_tags_of_the_link_it_came_from(hours, mailoutbox):
    url = "/book/?utm_source=app&utm_medium=nudge&utm_campaign=session-end"
    client_for().post(url, {"start": at(2, 16).isoformat(), "name": "Mia", "email": "mia@example.com"})
    p = Prospect.objects.get()
    assert (p.utm_source, p.utm_medium, p.utm_campaign) == ("app", "nudge", "session-end")


def test_a_booking_without_tags_keeps_the_first_visits(hours, mailoutbox):
    c = client_for()
    c.get("/book/?utm_source=tiktok&utm_campaign=sfx")
    c.post("/book/", {"start": at(2, 16).isoformat(), "name": "Mia", "email": "mia@example.com"})
    assert (Prospect.objects.get().utm_source, Prospect.objects.get().utm_campaign) == ("tiktok", "sfx")


def test_merging_records_keeps_the_latest_bookings_tags(hours, mailoutbox):
    BookingService(now=NOW).cancel(confirmed(at(2, 16), utm_source="tiktok"))
    merge_with_earlier(book(at(3, 16), utm_source="app", utm_campaign="home").prospect)
    assert (Prospect.objects.get().utm_source, Prospect.objects.get().utm_campaign) == ("app", "home")


def test_confirming_shows_the_booked_page(hours, tutor, mailoutbox):
    client_for().post("/book/", {"start": at(2, 16).isoformat(), "name": "Mia", "email": "mia@example.com",
                                 "level": "kana", "goals": "Travel to Kyoto"})
    c = client_for()
    res = c.post(link_path(mailoutbox[0], "/book/confirm/"))
    lesson = Lesson.objects.get()
    assert res.url == f"/book/{lesson.manage_token}/?confirmed=1"
    page = c.get(res.url).content.decode()
    for text in ("You're booked!", "Add to my calendar", "Pick another time", "What happens next", "Travel to Kyoto"):
        assert text in page
    assert "You're booked!" not in c.get(f"/book/{lesson.manage_token}/").content.decode()


def test_opening_the_link_again_goes_to_the_trial_page(hours):
    lesson = confirmed(at(2, 16))
    res = client_for().get(urlsplit(confirm_url(lesson)).path)
    assert res.status_code == 302 and res.url == f"/book/{lesson.manage_token}/"


def test_a_confirmed_trial_can_be_added_to_a_calendar(hours):
    pending = book(at(2, 17))
    assert client_for().get(f"/book/{pending.manage_token}/lesson.ics").status_code == 404
    lesson = confirmed(at(2, 16), email="ben@example.com")
    res = client_for().get(f"/book/{lesson.manage_token}/lesson.ics")
    assert res["Content-Type"] == "text/calendar" and b"Free trial Japanese lesson" in res.content


def test_a_wrong_confirmation_link_is_refused(hours):
    assert client_for().get("/book/confirm/not-a-real-code/").status_code == 404


def test_cancelling_an_unconfirmed_booking_removes_it(hours, mailoutbox):
    lesson = book(at(2, 16))
    client_for().post(f"/book/{lesson.manage_token}/cancel/")
    assert not Lesson.objects.exists() and not Prospect.objects.exists() and not mailoutbox


def test_stale_unconfirmed_bookings_are_cleared(hours):
    book(at(2, 16))
    assert discard_unconfirmed(NOW + timedelta(days=1)) == 0
    assert discard_unconfirmed(NOW + timedelta(days=3)) == 1 and not Prospect.objects.exists()


# ---------- 2. who may book ----------
def test_student_emails_are_sent_to_log_in(hours):
    User.objects.create_user("mia", password="x-12345-pw", role="student", email="Mia@Example.com")
    with pytest.raises(BookingError, match="student account"):
        book(at(2, 16))


def test_one_trial_per_person_unless_the_tutor_allows_more(hours):
    confirmed(at(2, 16))
    later = at(3, 9)
    with pytest.raises(BookingError, match="already had"):
        book(at(5, 16), now=later)
    config = BookingSettings.load()
    config.allow_repeat_trials = True
    config.save()
    assert book(at(5, 16), now=later).is_pending


def test_a_cancelled_trial_does_not_count(hours):
    lesson = confirmed(at(2, 16))
    BookingService().cancel(lesson)
    assert book(at(3, 16)).is_pending


# ---------- 3. trial times and the weekly limit ----------
def test_trials_can_be_packed_into_the_last_hour(hours):
    config = BookingSettings.load()
    config.trial_times = BookingSettings.TrialTimes.END_OF_BLOCK
    config.save()
    tuesday = [s for s in trial_slots() if s.date() == at(2, 0).date()]
    assert tuesday == [at(2, 19), at(2, 19, 15), at(2, 19, 30), at(2, 19, 45)]
    assert at(2, 16) in SlotFinder().slots(60)  # lessons are unchanged


def test_weekly_trial_limit(hours):
    config = BookingSettings.load()
    config.max_trials_per_week = 1
    config.save()
    confirmed(at(2, 16))
    starts = trial_slots()
    assert not [s for s in starts if s < at(8, 0)] and at(8, 16) in starts
    with pytest.raises(BookingError):
        book(at(3, 16), email="ben@example.com")


# ---------- 4 & 5. one record per person, conversion ----------
def test_rebooking_keeps_one_prospect_record(hours):
    first = confirmed(at(2, 16))
    BookingService().cancel(first)
    second = confirmed(at(3, 16), name="Mia T", goals="Travel")
    assert Prospect.objects.count() == 1 and second.prospect == first.prospect
    assert Prospect.objects.get().name == "Mia T"


def test_an_unconfirmed_booking_cannot_change_someones_details(hours):
    first = confirmed(at(2, 16))
    BookingService().cancel(first)
    book(at(3, 16), name="Not Mia")
    first.prospect.refresh_from_db()
    assert first.prospect.name == "Mia"


def test_conversion_moves_every_trial_and_the_time_zone(hours, tutor):
    lesson = confirmed(at(2, 16))
    student = User.objects.create_user("mia", email="mia@example.com", password="pw", role=User.Role.LEARNER)
    student.confirm_email()  # they made their own account and confirmed it
    client_for(tutor).post(f"/prospects/{lesson.prospect.pk}/make-student/")
    student.refresh_from_db()
    lesson.refresh_from_db()
    assert lesson.student == student and student.time_zone == "Europe/London"
    assert Prospect.objects.get().status == Prospect.Status.STUDENT


# ---------- 6 & 7. the Prospects page and the booking questions ----------
def test_booking_questions_are_saved_and_shown(hours, tutor, mailoutbox):
    client_for().post("/book/", {"start": at(2, 16).isoformat(), "name": "Mia", "email": "mia@example.com",
                                 "level": "kana", "goals": "Travel", "preferred_times": "Evenings"})
    client_for().post(link_path(mailoutbox[0], "/book/confirm/"))
    prospect = Prospect.objects.get()
    assert (prospect.level, prospect.goals, prospect.preferred_times) == ("kana", "Travel", "Evenings")
    to_tutor = next(m for m in mailoutbox if m.to == ["sensei@example.com"])
    assert "Level: I know some hiragana or katakana" in to_tutor.body and "Goals: Travel" in to_tutor.body


def prospect_page(tutor, now=at(3, 9)):
    with patch("django.utils.timezone.now", return_value=now):
        return client_for(tutor).get("/prospects/")


def test_prospects_table_rows_are_grouped_and_ordered(hours, tutor):
    confirmed(at(2, 16), now=at(1, 9))  # Mia: trial has passed
    confirmed(at(4, 16), email="ben@example.com", name="Ben")
    confirmed(at(1, 17), now=at(1, 9) - timedelta(days=1), email="eva@example.com", name="Eva")
    Prospect.objects.filter(name="Eva").update(status=Prospect.Status.ATTENDED)
    BookingService().cancel(confirmed(at(4, 17), email="ivy@example.com", name="Ivy"))
    book(at(4, 18), email="cat@example.com", name="Cat")  # unconfirmed: not shown
    rows = prospect_page(tutor).context["rows"]
    assert [(r["name"], r["group"]) for r in rows] == [
        ("Mia", "to_decide"), ("Ben", "upcoming"), ("Eva", "decided"), ("Ivy", "cancelled")]
    assert rows[0]["url"].startswith("/prospects/") and rows[3]["trial"] is None


def test_prospects_table_opens_on_the_groups_that_need_attention(hours, tutor):
    confirmed(at(4, 16))
    filters = prospect_page(tutor).context["filters"]
    assert [(f["key"], f["count"], f["checked"]) for f in filters] == [
        ("to_decide", 0, True), ("upcoming", 1, True), ("decided", 0, False), ("cancelled", 0, False)]


def test_prospects_page_loads_the_table_and_escapes_names(hours, tutor):
    confirmed(at(4, 16), name="<script>alert(1)</script>")
    page = prospect_page(tutor).content.decode()
    assert "dist/prospects.js" in page and 'id="prospect-rows"' in page
    assert "<script>alert(1)" not in page and "\\u003Cscript\\u003E" in page


def test_tutor_sets_status_and_notes(hours, tutor):
    prospect = confirmed(at(2, 16)).prospect
    client_for(tutor).post(f"/prospects/{prospect.pk}/", {"status": "attended", "notes": "Keen!"})
    prospect.refresh_from_db()
    assert (prospect.status, prospect.notes) == ("attended", "Keen!")


def test_prospects_page_is_for_the_tutor_only(hours):
    student = User.objects.create_user("aiko", password="x-12345-pw", role="student")
    assert client_for(student).get("/prospects/").status_code in (302, 403)
    assert client_for().get("/prospects/").status_code == 302


# ---------- 8 & 10d. timed emails ----------
def subjects(mailoutbox):
    return [m.subject for m in mailoutbox]


def test_follow_up_two_hours_after_the_trial(hours, mailoutbox):
    lesson = confirmed(at(2, 16))
    Prospect.objects.update(status=Prospect.Status.ATTENDED)
    send_due(lesson.end + timedelta(hours=1))
    assert "Thanks for your trial lesson" not in subjects(mailoutbox)
    send_due(lesson.end + timedelta(hours=2))
    send_due(lesson.end + timedelta(hours=3))
    assert subjects(mailoutbox).count("Thanks for your trial lesson") == 1


def test_no_follow_up_for_a_no_show(hours, mailoutbox):
    lesson = confirmed(at(2, 16))
    Prospect.objects.update(status=Prospect.Status.NO_SHOW)
    send_due(lesson.end + timedelta(hours=3))
    assert "Thanks for your trial lesson" not in subjects(mailoutbox)


def test_two_day_and_one_hour_reminders_for_trials(hours, mailoutbox):
    lesson = confirmed(at(2, 16))
    Lesson.objects.filter(pk=lesson.pk).update(created_at=lesson.start - timedelta(days=5))  # booked well ahead
    send_due(lesson.start - timedelta(hours=47))  # two-day reminder
    send_due(lesson.start - timedelta(minutes=50))
    send_due(lesson.start - timedelta(minutes=20))
    assert subjects(mailoutbox) == ["Reminder: your free trial lesson is coming up",
                                    "Your free trial lesson starts in about an hour"]


def test_a_trial_under_an_hour_away_gets_one_reminder(hours, mailoutbox):
    lesson = confirmed(at(2, 16))
    send_due(lesson.start - timedelta(minutes=30))
    assert subjects(mailoutbox) == ["Your free trial lesson starts in about an hour"]


def test_reminder_command_sends_and_tidies(hours, mailoutbox):
    confirmed(at(2, 16))
    book(at(3, 16), now=NOW - timedelta(days=3), email="ben@example.com")  # its link has run out
    out = StringIO()
    with patch("django.utils.timezone.now", return_value=at(2, 15, 30)):
        call_command("send_lesson_reminders", stdout=out)
    assert "1 one-hour reminder(s)" in out.getvalue() and "Removed 1 unconfirmed" in out.getvalue()


def test_emails_to_prospects_reply_to_the_tutor(hours, tutor, mailoutbox):
    book(at(2, 16))
    LessonMailer(Lesson.objects.get()).send("confirm", notify_tutor=False)
    assert mailoutbox[0].reply_to == ["sensei@example.com"]


# ---------- 9. becoming a student ----------
def test_a_trials_lesson_page_points_to_the_prospect_page(hours, tutor):
    lesson = confirmed(at(2, 16))
    page = client_for(tutor).get(f"/calendar/lessons/{lesson.pk}/").content.decode()
    assert f"/prospects/{lesson.prospect.pk}/" in page and "Make them a student" in page


# ---------- 10. privacy, clean-up, email previews ----------
def test_booking_page_has_a_privacy_note(hours):
    assert "we delete them after 12 months" in client_for().get("/book/").content.decode()


def test_old_prospects_are_purged(hours):
    old = confirmed(at(2, 16))
    Prospect.objects.update(created_at=at(2, 0))
    out = open("/dev/null", "w")
    with patch("django.utils.timezone.now", return_value=at(2, 0) + timedelta(days=400)):
        call_command("purge_old_prospects", "--dry-run", stdout=out)
        assert Prospect.objects.exists()
        call_command("purge_old_prospects", stdout=out)
    assert not Prospect.objects.exists() and not Lesson.objects.filter(pk=old.pk).exists()


def test_students_recent_lessons_do_not_stop_the_purge(hours):
    """Student lessons have no prospect; an empty value in "not in" used to match nobody."""
    confirmed(at(2, 16))
    Prospect.objects.update(created_at=at(2, 0))
    later = at(2, 0) + timedelta(days=400)
    student = User.objects.create(username="aiko", role=User.Role.STUDENT)
    Lesson.objects.create(student=student, start=later - timedelta(days=1), end=later - timedelta(hours=23))
    with patch("django.utils.timezone.now", return_value=later):
        call_command("purge_old_prospects", stdout=StringIO())
    assert not Prospect.objects.exists()


def test_email_previews_cover_every_email(tutor):
    groups = all_previews()
    subjects_ = [m.subject for previews in groups.values() for p in previews for m in p.messages]
    assert "Please confirm your free trial lesson" in subjects_ and "Thanks for your trial lesson" in subjects_
    assert "Your next step: create your JapanLang account" in subjects_ and "Reset your JapanLang password" in subjects_
    assert "Please confirm your email address" in subjects_
    assert "Welcome to JapanLang: your free flashcards are ready" in subjects_
    page = client_for(tutor).get("/calendar/emails/").content.decode()
    assert "Mia Tanaka" in page and "Nothing here is sent" in page


def test_email_previews_warn_while_emails_only_go_to_the_log(tutor, settings):
    settings.MAILERS = {"default": {"BACKEND": "config.mail.ReadableConsoleBackend"}}
    assert "Email isn't set up yet" in client_for(tutor).get("/calendar/emails/").content.decode()
    settings.MAILERS = {"default": {"BACKEND": "anymail.backends.postmark.EmailBackend"}}
    assert "Email isn't set up yet" not in client_for(tutor).get("/calendar/emails/").content.decode()


def test_signup_link_email_is_tagged(hours, tutor, mailoutbox):
    lesson = confirmed(at(2, 16))
    mailoutbox.clear()
    client_for(tutor).post(f"/prospects/{lesson.prospect.pk}/signup-link/")
    assert mailoutbox[0].tags == ["signup-link"]


# ---------- copy that keeps people from getting stuck ----------
def test_a_pending_trial_offers_a_way_out_of_a_wrong_address(hours, mailoutbox):
    response = client_for().post("/book/", {"start": at(2, 16).isoformat(), "name": "Mia", "email": "mia@example.com"},
                                 follow=True)
    assert "Typed the wrong address?" in response.content.decode()


def test_a_confirmed_trial_says_reminders_come_48_hours_before(hours, mailoutbox):
    client_for().post("/book/", {"start": at(2, 16).isoformat(), "name": "Mia", "email": "mia@example.com"})
    page = client_for().post(link_path(mailoutbox[0], "/book/confirm/"), follow=True).content.decode()
    assert "about 48 hours before" in page


def test_the_booking_page_has_a_fallback_for_a_full_calendar(hours):
    page = client_for().get("/book/").content.decode()
    assert "data-no-times" in page and "try the free flashcards" in page
