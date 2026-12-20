"""Lesson calendar and booking: free times, booking rules, pages and emails.

The clock is fixed at Monday 1 March 2027, 09:00 in Los Angeles. Open hours are
Monday–Friday 16:00–20:00. Booking rules: 60-minute lessons, 15-minute trials,
24 hours' notice, 28 days ahead, start times on the hour.
"""

from datetime import date, datetime, time, timedelta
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
from scheduling.models import BookingSettings, Lesson, LessonSeries, Prospect, TimeOff, WeeklyAvailability
from scheduling.series import SeriesExtender, stop_series
from scheduling.emails import LessonMailer
from scheduling.reminders import send_due
from scheduling.zones import in_zone

User = get_user_model()
pytestmark = pytest.mark.django_db
LA = ZoneInfo("America/Los_Angeles")
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=LA)  # a Monday


def at(day: int, hour: int, minute: int = 0) -> datetime:
    """A time in March 2027, Los Angeles."""
    return datetime(2027, 3, day, hour, minute, tzinfo=LA)


@pytest.fixture(autouse=True)
def fixed_clock(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    cache.clear()
    with patch("django.utils.timezone.now", return_value=NOW):
        yield


@pytest.fixture
def config():
    return BookingSettings.load()


@pytest.fixture
def hours():
    for weekday in range(5):
        WeeklyAvailability.objects.create(weekday=weekday, start_time=time(16), end_time=time(20))


@pytest.fixture
def tutor():
    return User.objects.create_user("sensei", password="pw-12345-x", role="tutor", email="sensei@example.com")


@pytest.fixture
def student():
    return User.objects.create_user("aiko", password="pw-12345-x", role="student", email="aiko@example.com")


@pytest.fixture
def other_student():
    return User.objects.create_user("ben", password="pw-12345-x", role="student")


def client_for(user=None):
    c = Client()
    if user:
        c.force_login(user)
    return c


def lesson_for(student, start, minutes=60, **extra):
    return Lesson.objects.create(student=student, start=start, end=start + timedelta(minutes=minutes), **extra)


def booked_early(lesson):
    """As if booked a week ahead, so the two-day reminder is due (lessons booked inside 48 hours get none)."""
    Lesson.objects.filter(pk=lesson.pk).update(created_at=lesson.start - timedelta(days=7))
    return lesson


def slots(minutes=60, **kwargs):
    return SlotFinder(**kwargs).slots(minutes)


def on_day(starts, day):
    return [s.astimezone(LA).strftime("%H:%M") for s in starts if s.astimezone(LA).day == day]


# ---------- free times ----------
def test_slots_follow_open_hours_and_notice(hours):
    starts = slots()
    assert on_day(starts, 1) == []  # today is inside the 24h notice
    assert on_day(starts, 2) == ["16:00", "17:00", "18:00", "19:00"]
    assert on_day(starts, 6) == [] and on_day(starts, 7) == []  # weekend: no open hours


def test_notice_cuts_into_the_next_day(hours, config):
    config.notice_hours = 32  # earliest is Tuesday 17:00
    config.save()
    assert on_day(slots(), 2)[0] == "17:00"


def test_trial_slots_are_shorter(hours):
    assert on_day(slots(15), 2)[-1] == "19:00"  # still on the hour


def test_booked_lesson_blocks_overlapping_starts(hours, student):
    lesson_for(student, at(2, 17))
    assert on_day(slots(), 2) == ["16:00", "18:00", "19:00"]


def test_cancelled_lessons_free_their_time(hours, student):
    lesson_for(student, at(2, 17), status=Lesson.Status.CANCELLED)
    assert "17:00" in on_day(slots(), 2)


def test_buffer_keeps_a_break_around_lessons(hours, student, config):
    config.buffer_minutes = 15
    config.save()
    lesson_for(student, at(2, 17))
    assert on_day(slots(), 2) == ["19:00"]  # 16:00 and 18:00 would touch the break around 17:00


def test_time_off_blocks_slots(hours):
    TimeOff.objects.create(start=at(3, 0), end=at(4, 0), reason="Dentist")
    assert on_day(slots(), 3) == []
    assert on_day(slots(), 4)


def test_nothing_beyond_the_booking_window(hours):
    last = max(slots()).astimezone(LA).date()
    assert last == date(2027, 3, 29)  # 28 days after today (a Monday)


def test_daylight_saving_keeps_local_hours(hours):
    # US clocks spring forward on 14 March 2027; open hours stay at 16:00 local.
    assert on_day(slots(), 15)[0] == "16:00"
    assert [s for s in slots() if s.astimezone(LA).day == 15][0].utcoffset() == timedelta(hours=-7)


def test_is_bookable_checks_alignment_and_exclusion(hours, student):
    finder = SlotFinder()
    assert finder.is_bookable(at(2, 16), 60)
    assert not finder.is_bookable(at(2, 16, 30), 60)  # not on the hour
    assert not finder.is_bookable(at(2, 21), 60)  # outside open hours
    lesson = lesson_for(student, at(2, 16))
    assert not SlotFinder().is_bookable(at(2, 16), 60)
    assert SlotFinder().is_bookable(at(2, 16), 60, exclude=lesson)


# ---------- weekly series ----------
def make_series(student, weekday=1, hour=17, **extra):
    return LessonSeries.objects.create(
        student=student, weekday=weekday, start_time=time(hour), starts_on=date(2027, 3, 1), **extra
    )


def test_series_creates_weekly_lessons_ahead(student, config):
    series = make_series(student)
    made = SeriesExtender(config).extend(series)
    starts = list(series.lessons.values_list("start", flat=True))
    assert made == len(starts) == 6  # Tuesdays from 2 March to the horizon (42 days)
    assert all(s.astimezone(LA).weekday() == 1 and s.astimezone(LA).hour == 17 for s in starts)
    assert SeriesExtender(config).extend(series) == 0  # running again creates nothing new


def test_series_skips_clashes_and_cancelled_weeks(student, other_student, config):
    lesson_for(other_student, at(9, 17))
    series = make_series(student)
    SeriesExtender(config).extend(series)
    first = series.lessons.get(start=at(2, 17))
    BookingService().cancel(first, by_tutor=True)
    SeriesExtender(config).extend(series)
    assert not series.lessons.filter(start=at(9, 17)).exists()
    assert series.lessons.filter(start=at(2, 17)).get().status == Lesson.Status.CANCELLED


def test_series_times_are_not_bookable(hours, student):
    make_series(student)
    assert "17:00" not in on_day(slots(), 2)  # created on the fly when free times are worked out


def test_stop_series_cancels_future_lessons(student, config):
    series = make_series(student)
    SeriesExtender(config).extend(series)
    assert len(stop_series(series)) == 6
    assert not series.lessons.scheduled().exists()
    series.refresh_from_db()
    assert not series.active and series.ends_on == date(2027, 3, 1)


# ---------- booking rules ----------
def test_student_books_a_free_time(hours, student, config):
    config.default_meeting_link = "https://meet.example.com/room"
    config.save()
    lesson = BookingService().book_for_student(student, at(2, 16))
    assert lesson.end == at(2, 17) and lesson.meeting_link == "https://meet.example.com/room"
    with pytest.raises(BookingError):
        BookingService().book_for_student(student, at(2, 16))  # already taken


def test_cannot_book_outside_rules(hours, student):
    for start in (at(1, 17), at(2, 21), at(2, 16, 15), at(31, 16)):  # notice, closed, step, too far ahead
        with pytest.raises(BookingError):
            BookingService().book_for_student(student, start)
    assert not Lesson.objects.exists()


def test_reschedule_and_notice_rules(hours, student):
    lesson = BookingService().book_for_student(student, at(3, 16))
    BookingService().reschedule(lesson, at(4, 18))
    assert lesson.start == at(4, 18) and lesson.end == at(4, 19)
    later = BookingService(now=at(4, 1))  # 17 hours before
    assert not later.can_change(lesson)
    with pytest.raises(BookingError, match="24 hours"):
        later.reschedule(lesson, at(5, 18))


def test_reschedule_can_reuse_own_time(hours, student, config):
    config.buffer_minutes = 15
    config.save()
    lesson = BookingService().book_for_student(student, at(3, 16))
    BookingService().reschedule(lesson, at(3, 17))  # only its own old lesson's break is in the way
    assert lesson.start == at(3, 17)


def test_open_hours_not_on_the_hour_start_at_the_next_hour():
    WeeklyAvailability.objects.create(weekday=5, start_time=time(10, 30), end_time=time(13))
    assert on_day(slots(), 6) == ["11:00", "12:00"]


def test_cancel_rules(hours, student):
    lesson = BookingService().book_for_student(student, at(3, 16))
    with pytest.raises(BookingError):
        BookingService(now=at(3, 1)).cancel(lesson)
    BookingService(now=at(3, 1)).cancel(lesson, by_tutor=True)
    assert lesson.status == Lesson.Status.CANCELLED and lesson.cancelled_at is not None


def mia(**extra):
    return {"name": "Mia", "email": "mia@example.com", "message": "Hi!", **extra}


def book_confirmed_trial(start, **extra):
    service = BookingService()
    return service.confirm_trial(service.book_trial(start, mia(**extra)))


def test_trial_booking_creates_prospect_once_per_email(hours):
    lesson = BookingService().book_trial(at(2, 16), mia())
    assert lesson.kind == Lesson.Kind.TRIAL and lesson.duration == timedelta(minutes=15)
    assert lesson.prospect.name == "Mia" and lesson.attendee_email == "mia@example.com"
    again = BookingService().book_trial(at(3, 16), mia(email="MIA@example.com"))
    with pytest.raises(BookingError, match="already have"):  # told by email, and can't confirm (F30)
        BookingService().confirm_trial(again)


def test_tutor_can_book_anywhere_but_not_on_top(student, other_student):
    lesson = BookingService().tutor_save(Lesson(student=student, start=at(1, 10), end=at(1, 11)))
    assert lesson.pk  # short notice, outside open hours: fine for the tutor
    with pytest.raises(BookingError, match="clashes"):
        BookingService().tutor_save(Lesson(student=other_student, start=at(1, 10, 30), end=at(1, 11, 30)))


# ---------- free-times API ----------
def test_trial_slots_are_public(hours):
    data = client_for().get("/api/schedule/slots/?kind=trial").json()
    assert data["minutes"] == 15 and data["slots"]


def test_lesson_slots_need_login(hours, student):
    assert client_for().get("/api/schedule/slots/?kind=lesson").status_code in (401, 403)
    data = client_for(student).get("/api/schedule/slots/?kind=lesson").json()
    assert data["minutes"] == 60 and datetime.fromisoformat(data["slots"][0]) == at(2, 16)


def test_slots_count_own_lesson_as_free_when_changing(hours, student, other_student, config):
    config.buffer_minutes = 30  # the lesson's break blocks 17:00 for everyone else
    config.save()
    lesson = lesson_for(student, at(2, 16))
    first = lambda c, q: datetime.fromisoformat(c.get(f"/api/schedule/slots/?kind=lesson{q}").json()["slots"][0])
    assert first(client_for(student), "") == at(2, 18)
    assert first(client_for(student), f"&lesson={lesson.pk}") == at(2, 17)  # its own 16:00 isn't offered
    assert first(client_for(other_student), f"&lesson={lesson.pk}") == at(2, 18)  # not theirs


def test_slots_reveal_no_names(hours, student):
    lesson_for(student, at(2, 16))
    assert b"aiko" not in client_for().get("/api/schedule/slots/?kind=trial").content


# ---------- student pages ----------
def test_student_books_through_the_page(hours, student, tutor, mailoutbox):
    res = client_for(student).post("/lessons/book/", {"start": at(2, 16).isoformat()})
    assert res.status_code == 302 and res.url == "/lessons/"
    assert Lesson.objects.get().student == student
    to_student = next(m for m in mailoutbox if m.to == ["aiko@example.com"])
    assert "booked" in to_student.subject and to_student.attachments[0][0] == "lesson.ics"
    assert any(m.to == ["sensei@example.com"] for m in mailoutbox)


def test_booking_page_shows_errors(hours, student):
    page = client_for(student).post("/lessons/book/", {"start": at(2, 21).isoformat()}).content.decode()
    assert "isn&#x27;t available" in page and not Lesson.objects.exists()
    page = client_for(student).post("/lessons/book/", {"start": "nonsense"}).content.decode()
    assert "pick a time" in page


def test_my_lessons_page_is_simple(hours, student):
    soon, later = lesson_for(student, at(2, 8)), lesson_for(student, at(3, 16))
    page = client_for(student).get("/lessons/").content.decode()
    assert "Next lesson" in page and "data-slot-picker" not in page  # no picker here
    assert f"/lessons/{later.pk}/change/" in page and f"/lessons/{soon.pk}/change/" not in page
    assert "message your tutor" in page


def test_booking_page_has_the_time_picker(hours, student):
    page = client_for(student).get("/lessons/book/").content.decode()
    assert "data-slot-picker" in page and "js/slot_weeks.js" in page and "kind=lesson" in page
    assert "dist/calendar" not in page  # the big calendar is only for the tutor


def test_trial_page_has_the_time_picker_with_a_soonest_time_button(hours):
    page = Client().get("/book/").content.decode()
    assert "data-slot-picker" in page and "data-soonest" in page and "kind=trial" in page
    assert "15 minutes · your time zone" in page and "dist/calendar" not in page


def test_student_changes_and_cancels(hours, student, mailoutbox):
    lesson = lesson_for(student, at(3, 16))
    c = client_for(student)
    assert c.post(f"/lessons/{lesson.pk}/change/", {"start": at(4, 17).isoformat()}).url == "/lessons/"
    lesson.refresh_from_db()
    assert lesson.start == at(4, 17)
    c.post(f"/lessons/{lesson.pk}/cancel/")
    lesson.refresh_from_db()
    assert lesson.status == Lesson.Status.CANCELLED
    assert [m.subject for m in mailoutbox if m.to == ["aiko@example.com"]][-1].endswith("cancelled")


def test_lesson_cancel_asks_first_on_its_own_page(hours, student):
    lesson = lesson_for(student, at(3, 16))
    c = client_for(student)
    listing = c.get("/lessons/").content.decode()
    assert f'href="/lessons/{lesson.pk}/cancel/"' in listing and "data-confirm" not in listing
    page = c.get(f"/lessons/{lesson.pk}/cancel/").content.decode()
    assert "Cancel this lesson?" in page and "Yes, cancel it" in page and 'href="/lessons/"' in page
    assert "lesson-time" in page and "Shown in your time zone" in page
    lesson.refresh_from_db()
    assert lesson.status == Lesson.Status.SCHEDULED  # looking doesn't cancel


def test_lesson_cancel_page_too_close_goes_back_to_the_list(hours, student):
    soon = lesson_for(student, at(2, 8))
    assert client_for(student).get(f"/lessons/{soon.pk}/cancel/").url == "/lessons/"


def test_students_cannot_see_others_cancel_page(hours, student, other_student):
    lesson = lesson_for(student, at(3, 16))
    assert client_for(other_student).get(f"/lessons/{lesson.pk}/cancel/").status_code == 404


def test_students_cannot_touch_others_lessons(hours, student, other_student):
    lesson = lesson_for(student, at(3, 16))
    c = client_for(other_student)
    assert c.get(f"/lessons/{lesson.pk}/change/").status_code == 404
    assert c.post(f"/lessons/{lesson.pk}/cancel/").status_code == 404


def test_tutor_is_sent_to_calendar_from_student_pages(tutor):
    assert client_for(tutor).get("/lessons/").url == "/calendar/"


# ---------- tutor pages ----------
def test_tutor_pages_render(tutor, student, hours):
    lesson = lesson_for(student, at(2, 16))
    c = client_for(tutor)
    for url in ["/calendar/", "/calendar/settings/", "/calendar/lessons/new/", f"/calendar/lessons/{lesson.pk}/",
                f"/calendar/lessons/new/?start={at(2, 18).isoformat()}&student={student.pk}"]:
        assert c.get(url).status_code == 200, url


def test_tutor_pages_are_tutor_only(student):
    c = client_for(student)
    assert c.get("/calendar/").status_code == 403
    assert c.get("/api/schedule/events/?start=2027-03-01T00:00:00Z&end=2027-03-08T00:00:00Z").status_code == 403


def test_tutor_events_feed(tutor, student, hours):
    lesson_for(student, at(2, 16))
    TimeOff.objects.create(start=at(3, 0), end=at(4, 0), reason="Holiday")
    events = client_for(tutor).get(
        "/api/schedule/events/", {"start": at(1, 0).isoformat(), "end": at(8, 0).isoformat()}
    ).json()
    kinds = [e.get("display", "lesson") if "display" in e else "lesson" for e in events]
    assert kinds.count("lesson") == 1 and kinds.count("background") == 5 + 1 + 1  # Mon–Fri hours, next Mon, time off
    assert next(e for e in events if "display" not in e)["title"] == "aiko"


def test_tutor_drags_a_lesson(tutor, student, other_student, mailoutbox):
    lesson = lesson_for(student, at(2, 16))
    lesson_for(other_student, at(5, 10))
    c = client_for(tutor)
    move = lambda start: c.post(f"/api/schedule/lessons/{lesson.pk}/move/", {"start": start.isoformat()},
                                content_type="application/json")
    assert move(at(4, 9)).status_code == 200
    lesson.refresh_from_db()
    assert lesson.start == at(4, 9) and lesson.end == at(4, 10)
    assert move(at(5, 9, 30)).status_code == 409  # clashes with Ben
    assert any("moved" in m.subject for m in mailoutbox)


def test_tutor_creates_edits_and_cancels(tutor, student, mailoutbox):
    c = client_for(tutor)
    res = c.post("/calendar/lessons/new/", {"student": student.pk, "start": "2027-03-02T10:00", "minutes": 45})
    assert res.status_code == 302
    lesson = Lesson.objects.get()
    assert lesson.start == at(2, 10) and lesson.duration == timedelta(minutes=45)
    c.post(f"/calendar/lessons/{lesson.pk}/", {"student": student.pk, "start": "2027-03-02T11:00", "minutes": 45,
                                               "tutor_notes": "Bring kanji list"})
    lesson.refresh_from_db()
    assert lesson.start == at(2, 11) and lesson.tutor_notes == "Bring kanji list"
    c.post(f"/calendar/lessons/{lesson.pk}/cancel/")
    lesson.refresh_from_db()
    assert lesson.status == Lesson.Status.CANCELLED
    assert [m.subject for m in mailoutbox] == [
        "Your Japanese lesson is booked", "Your Japanese lesson has moved", "Your Japanese lesson is cancelled"]


def test_tutor_settings_forms(tutor, student, config):
    c = client_for(tutor)
    c.post("/calendar/settings/hours/", {"weekday": 2, "start_time": "09:00", "end_time": "12:00"})
    c.post("/calendar/settings/hours/", {"weekday": 2, "start_time": "12:00", "end_time": "09:00"})  # invalid
    assert WeeklyAvailability.objects.count() == 1
    c.post("/calendar/settings/time-off/", {"start": "2027-03-10T00:00", "end": "2027-03-11T00:00", "reason": "Trip"})
    c.post("/calendar/settings/series/", {"student": student.pk, "weekday": 3, "start_time": "15:00",
                                          "starts_on": "2027-03-01"})
    assert TimeOff.objects.count() == 1 and Lesson.objects.filter(series__isnull=False).count() == 6
    c.post("/calendar/settings/", {"time_zone": "America/Los_Angeles", "default_meeting_link": "https://zoom.example.com/j/1", "lesson_minutes": 60,
                                   "trial_minutes": 15, "notice_hours": 12, "days_ahead": 14,
                                   "buffer_minutes": 0, "max_trials_per_week": 0, "trial_times": "any"})
    config.refresh_from_db()
    assert config.notice_hours == 12 and config.default_meeting_link.endswith("/j/1")
    block = WeeklyAvailability.objects.get()
    c.post(f"/calendar/settings/hours/{block.pk}/delete/")
    assert not WeeklyAvailability.objects.exists()


def test_feed_needs_the_secret_token(student, config):
    lesson_for(student, at(2, 16), meeting_link="https://meet.example.com/x")
    res = client_for().get(f"/calendar/feed/{config.feed_token}.ics")
    assert res.status_code == 200 and b"BEGIN:VEVENT" in res.content and b"aiko" in res.content
    assert client_for().get("/calendar/feed/00000000-0000-0000-0000-000000000000.ics").status_code == 404


# ---------- prospects ----------
def trial_post(c, start, **extra):
    data = {"start": start.isoformat(), "name": "Mia", "email": "mia@example.com", "message": "", "website": ""}
    return c.post("/book/", {**data, **extra})


def test_trial_booking_page_is_public(hours):
    page = client_for().get("/book/").content.decode()
    assert "free 15-minute trial" in page and "kind=trial" in page and ">Log in<" in page and "Start free" in page


def test_booking_form_is_in_a_window_that_reopens_after_errors(hours):
    page = client_for().get("/book/").content.decode()
    assert "<dialog" in page and "data-picker-dialog" in page and "data-reopen" not in page
    page = trial_post(client_for(), at(2, 16), email="not-an-email").content.decode()
    assert "data-reopen" in page and "Enter a valid email address" in page


def confirm_link(message) -> str:
    """The path of the confirmation link in an email."""
    url = next(line for line in message.body.splitlines() if "/book/confirm/" in line).strip()
    return urlsplit(url).path


def test_prospect_books_and_manages_trial(hours, tutor, mailoutbox):
    c = client_for()
    res = trial_post(c, at(2, 16))
    lesson = Lesson.objects.get()
    assert res.url == f"/book/{lesson.manage_token}/" and lesson.is_pending
    assert "booked yet" in c.get(res.url).content.decode()
    assert [m.subject for m in mailoutbox] == ["Please confirm your free trial lesson"]  # the tutor isn't told yet
    c.post(confirm_link(mailoutbox[0]))
    lesson.refresh_from_db()
    assert lesson.is_scheduled and str(lesson.manage_token) in mailoutbox[1].body
    assert "Your free trial lesson" in c.get(res.url).content.decode()
    c.post(f"/book/{lesson.manage_token}/change/", {"start": at(3, 17).isoformat()})
    lesson.refresh_from_db()
    assert lesson.start == at(3, 17)
    assert "Cancel your trial?" in c.get(f"/book/{lesson.manage_token}/cancel/").content.decode()
    c.post(f"/book/{lesson.manage_token}/cancel/")
    lesson.refresh_from_db()
    assert lesson.status == Lesson.Status.CANCELLED


def test_honeypot_and_rate_limit(hours):
    c = client_for()
    trial_post(c, at(2, 16), website="http://spam.example")
    assert not Lesson.objects.exists()
    for i in range(6):
        trial_post(c, at(2 + i // 4, 16 + i % 4), email=f"p{i}@example.com")
    assert Lesson.objects.count() == 5  # limit of 5 per hour; the 6th is refused


def test_logged_in_student_goes_to_lesson_booking(student):
    assert client_for(student).get("/book/").url == "/lessons/book/"


def test_convert_prospect_to_student(hours, tutor):
    lesson = book_confirmed_trial(at(2, 16))
    mia = User.objects.create_user("mia", email="mia@example.com", password="pw", role=User.Role.LEARNER)
    mia.confirm_email()
    c = client_for(tutor)
    assert "Make them a student" in c.get(f"/prospects/{lesson.prospect.pk}/").content.decode()
    c.post(f"/prospects/{lesson.prospect.pk}/make-student/")
    lesson.refresh_from_db()
    assert lesson.student.email == "mia@example.com" and Prospect.objects.get().student == lesson.student


# ---------- reminders & home pages ----------
def test_reminders_are_sent_once(student, mailoutbox):
    booked_early(lesson_for(student, at(2, 8)))  # within 48 hours
    booked_early(lesson_for(student, at(4, 16)))  # later
    call_command("send_lesson_reminders", stdout=open("/dev/null", "w"))
    call_command("send_lesson_reminders", stdout=open("/dev/null", "w"))
    assert [m.subject for m in mailoutbox] == ["Reminder: your Japanese lesson is coming up"]


def test_lessons_get_a_one_hour_reminder_too(student, mailoutbox):
    lesson = booked_early(lesson_for(student, at(2, 8)))
    send_due(lesson.start - timedelta(hours=47))  # two-day reminder
    send_due(lesson.start - timedelta(minutes=50))
    send_due(lesson.start - timedelta(minutes=20))  # nothing more
    assert [m.subject for m in mailoutbox] == ["Reminder: your Japanese lesson is coming up",
                                               "Your Japanese lesson starts in about an hour"]


def test_a_lesson_under_an_hour_away_gets_one_reminder(student, mailoutbox):
    lesson = lesson_for(student, at(2, 8))
    send_due(lesson.start - timedelta(minutes=30))
    assert [m.subject for m in mailoutbox] == ["Your Japanese lesson starts in about an hour"]


def test_the_two_day_reminder_comes_while_it_can_still_change(student, mailoutbox):
    lesson = booked_early(lesson_for(student, at(3, 8)))
    send_due(lesson.start - timedelta(hours=49))  # not yet
    send_due(lesson.start - timedelta(hours=47))
    send_due(lesson.start - timedelta(hours=20))  # once only
    assert len(mailoutbox) == 1
    body = mailoutbox[0].body
    assert "coming up on" in body and "Need to change or cancel? You can do that here until" in body
    assert "too close" not in body and "View or change your booking" in mailoutbox[0].alternatives[0][0]


def test_a_lesson_booked_inside_48_hours_gets_no_two_day_reminder(student, mailoutbox):
    lesson = lesson_for(student, at(2, 8))
    Lesson.objects.filter(pk=lesson.pk).update(created_at=lesson.start - timedelta(hours=30))
    send_due(lesson.start - timedelta(hours=20))
    send_due(lesson.start - timedelta(minutes=50))
    assert [m.subject for m in mailoutbox] == ["Your Japanese lesson starts in about an hour"]


def test_moving_a_lesson_into_the_window_counts_as_its_reminder(student, mailoutbox):
    lesson = booked_early(lesson_for(student, at(5, 8)))
    BookingService(now=NOW).tutor_move(lesson, NOW + timedelta(hours=30))
    lesson.refresh_from_db()
    assert lesson.reminder_sent_at == NOW and lesson.soon_reminder_sent_at is None


def test_moving_a_lesson_further_out_resets_its_reminders(student):
    lesson = booked_early(lesson_for(student, at(2, 8), reminder_sent_at=NOW, soon_reminder_sent_at=NOW))
    BookingService(now=NOW).tutor_move(lesson, NOW + timedelta(days=6))
    lesson.refresh_from_db()
    assert lesson.reminder_sent_at is None and lesson.soon_reminder_sent_at is None


def test_the_one_hour_reminder_offers_no_change_link(student, mailoutbox):
    lesson = booked_early(lesson_for(student, at(2, 8)))
    send_due(lesson.start - timedelta(minutes=50))
    for msg in mailoutbox:
        html = msg.alternatives[0][0]
        assert "/lessons/" not in msg.body.split("Best wishes")[0] and "View or change" not in html
        assert "too close to the lesson to change or cancel it online" in msg.body
        assert "too close to the lesson" in html


def test_a_lesson_far_enough_ahead_says_until_when_it_can_change(student):
    lesson = lesson_for(student, at(4, 16))
    mailer = LessonMailer(lesson, NOW)
    msg = mailer.to_attendee("booked")
    deadline = in_zone(lesson.start - timedelta(hours=24), mailer.attendee_zone())
    assert f"until {deadline:%A} {deadline.day} {deadline:%B}, {deadline.hour % 12 or 12}:{deadline:%M %p}" in msg.body and "/lessons/" in msg.body
    assert "too close" not in msg.body and "View or change your booking" in msg.alternatives[0][0]


def test_a_short_notice_booking_says_to_reply_instead(student):
    lesson = lesson_for(student, NOW + timedelta(hours=3))  # the tutor can book at short notice
    msg = LessonMailer(lesson, NOW).to_attendee("booked")
    assert "too close to the lesson" in msg.body and "Need to change or cancel" not in msg.body


def test_home_pages_show_lessons(tutor, student):
    lesson_for(student, at(1, 15))
    assert "Next lesson" in client_for(student).get("/").content.decode()
    assert "/calendar/lessons/" in client_for(tutor).get("/").content.decode()


def test_student_detail_lists_lessons(tutor, student):
    lesson = lesson_for(student, at(2, 16))
    page = client_for(tutor).get(f"/students/{student.pk}/").content.decode()
    assert f"/calendar/lessons/{lesson.pk}/" in page


def test_email_failure_does_not_break_booking(hours, student):
    with patch("scheduling.emails.EmailMessage.send", side_effect=OSError("SMTP down")):
        res = client_for(student).post("/lessons/book/", {"start": at(2, 16).isoformat()})
    assert res.status_code == 302 and Lesson.objects.exists()


# ---------- time zones ----------
TOKYO = ZoneInfo("Asia/Tokyo")


def move_tutor_to(config, name):
    config.time_zone = name
    config.save()


def test_tutor_zone_defaults_to_the_server_setting(config):
    assert config.time_zone == "America/Los_Angeles"


def test_changing_tutor_zone_never_moves_lessons(hours, student, config):
    booked = lesson_for(student, at(2, 16))
    series = make_series(student)  # Tuesdays 17:00, set up in Los Angeles
    SeriesExtender(config).extend(series)
    before = set(Lesson.objects.values_list("start", flat=True))
    move_tutor_to(config, "Asia/Tokyo")
    SeriesExtender(config).extend(series)
    booked.refresh_from_db()
    after = set(Lesson.objects.values_list("start", flat=True))
    assert booked.start == at(2, 16) and before <= after  # nothing moved
    # Any new weekly lesson (the window now ends a day later) is still Tuesday 17:00 in Los Angeles:
    assert all((s.astimezone(LA).weekday(), s.astimezone(LA).hour) == (1, 17) for s in after - before)
    assert series.time_zone == "America/Los_Angeles"


def test_new_series_use_the_tutor_zone_at_setup(student, config):
    move_tutor_to(config, "Asia/Tokyo")
    series = make_series(student, weekday=2, hour=9)
    SeriesExtender(config).extend(series)
    first = series.lessons.order_by("start").first().start.astimezone(TOKYO)
    assert series.time_zone == "Asia/Tokyo" and (first.hour, first.weekday()) == (9, 2)


def test_open_hours_follow_the_tutor_zone(hours, config):
    move_tutor_to(config, "Asia/Tokyo")
    first = SlotFinder().slots(60)[0].astimezone(TOKYO)
    assert (first.hour, first.minute) == (16, 0)


def test_settings_page_changes_zone(tutor, config):
    client_for(tutor).post("/calendar/settings/", {"time_zone": "Europe/London", "lesson_minutes": 60,
                                                   "trial_minutes": 15, "notice_hours": 24, "days_ahead": 28,
                                                   "buffer_minutes": 0, "max_trials_per_week": 0,
                                                   "trial_times": "any"})
    config.refresh_from_db()
    assert config.time_zone == "Europe/London"
    page = client_for(tutor).get("/calendar/").content.decode()
    assert 'data-time-zone="Europe/London"' in page and 'data-show-zone="Europe/London"' in page


def test_tutor_forms_read_times_in_tutor_zone(tutor, student, config):
    move_tutor_to(config, "Asia/Tokyo")
    client_for(tutor).post("/calendar/lessons/new/", {"student": student.pk, "start": "2027-03-02T10:00", "minutes": 60})
    assert Lesson.objects.get().start == datetime(2027, 3, 2, 10, tzinfo=TOKYO)


def test_student_zone_saved_when_booking(hours, student):
    client_for(student).post("/lessons/book/", {"start": at(2, 16).isoformat(), "time_zone": "Asia/Tokyo"})
    student.refresh_from_db()
    assert student.time_zone == "Asia/Tokyo"


def test_bad_zone_is_ignored(hours, student):
    client_for(student).post("/lessons/book/", {"start": at(2, 16).isoformat(), "time_zone": "Mars/Base"})
    student.refresh_from_db()
    assert student.time_zone == "" and Lesson.objects.exists()


def test_student_zone_saved_at_login(student):
    Client().post("/login/", {"username": "aiko", "password": "pw-12345-x", "time_zone": "Europe/Berlin"})
    student.refresh_from_db()
    assert student.time_zone == "Europe/Berlin"


def test_view_as_student_does_not_save_tutor_zone(hours, tutor, student):
    c = client_for(tutor)
    c.post(f"/students/{student.pk}/impersonate/")
    c.post("/lessons/book/", {"start": at(2, 16).isoformat(), "time_zone": "Asia/Tokyo"})
    student.refresh_from_db()
    assert student.time_zone == "" and Lesson.objects.filter(student=student).exists()


def test_prospect_zone_saved(hours):
    trial_post(client_for(), at(2, 16), time_zone="Asia/Tokyo")
    assert Prospect.objects.get().time_zone == "Asia/Tokyo"


def test_emails_use_each_readers_zone(hours, tutor, student, mailoutbox):
    student.time_zone = "Asia/Tokyo"
    student.save()
    client_for(student).post("/lessons/book/", {"start": at(2, 16).isoformat()})
    to_student = next(m for m in mailoutbox if m.to == ["aiko@example.com"])
    to_tutor = next(m for m in mailoutbox if m.to == ["sensei@example.com"])
    assert "Wednesday 3 March 2027, 9:00 AM" in to_student.body and "(Tokyo)" in to_student.body
    assert "Tuesday 2 March 2027, 16:00" in to_tutor.body and "Their time: Wednesday 09:00 (Tokyo)" in to_tutor.body


def test_tutor_lesson_page_shows_their_time(tutor, student):
    student.time_zone = "Asia/Tokyo"
    student.save()
    lesson = lesson_for(student, at(2, 16))
    assert "Their time: Wed 3 Mar, 09:00 (Tokyo)" in client_for(tutor).get(f"/calendar/lessons/{lesson.pk}/").content.decode()


def test_same_clock_zone_is_not_repeated(tutor, student):
    student.time_zone = "America/Vancouver"  # same clock as Los Angeles
    student.save()
    lesson = lesson_for(student, at(2, 16))
    assert "Their time" not in client_for(tutor).get(f"/calendar/lessons/{lesson.pk}/").content.decode()


def test_lesson_emails_are_tagged_by_event_and_reader(hours, tutor, student, mailoutbox):
    client_for(student).post("/lessons/book/", {"start": at(2, 16).isoformat()})
    to_student = next(m for m in mailoutbox if m.to == ["aiko@example.com"])
    to_tutor = next(m for m in mailoutbox if m.to == ["sensei@example.com"])
    assert to_student.tags == ["booked"] and to_tutor.tags == ["tutor-booked"]


def test_trial_confirmation_email_is_tagged_confirm(hours, tutor, mailoutbox):
    trial_post(client_for(), at(2, 16))
    assert [m.tags for m in mailoutbox if m.to == ["mia@example.com"]] == [["confirm"]]
