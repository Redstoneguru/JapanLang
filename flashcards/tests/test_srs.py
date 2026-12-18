"""The FSRS wrapper (flashcards/srs.py): study days run 4am to 4am on the student's clock,
new cards are due the next study day, and the scheduler follows the settings."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest
from fsrs import State

from flashcards import srs

from .helpers import FORGOT, GOT_IT, LA, TOKYO, local

ZONES = ["America/Los_Angeles", "Europe/London", "Asia/Tokyo", "Australia/Lord_Howe", "Asia/Kathmandu",
         "Pacific/Chatham", "America/St_Johns", "Pacific/Kiritimati", "Etc/GMT+12", "Africa/Casablanca"]


@pytest.fixture(autouse=True)
def _fresh_scheduler():
    srs._scheduler.cache_clear()
    yield
    srs._scheduler.cache_clear()


@pytest.mark.parametrize("text, day", [
    ("2027-01-05 03:59", "2027-01-04"), ("2027-01-05 04:00", "2027-01-05"),
    ("2027-01-05 00:00", "2027-01-04"), ("2027-01-05 23:59", "2027-01-05"),
])
def test_study_date_turns_over_at_4am(text, day):
    assert srs.study_date(local(text), LA).isoformat() == day


@pytest.mark.parametrize("name", ZONES)
def test_every_moment_is_inside_its_study_day(name):
    zone, moment = ZoneInfo(name), datetime(2026, 1, 1, tzinfo=UTC)
    while moment < datetime(2027, 1, 1, tzinfo=UTC):
        start, end = srs.study_day_start(moment, zone), srs.next_study_day(moment, zone)
        assert start <= moment < end and timedelta(hours=22) <= end - start <= timedelta(hours=26)
        moment += timedelta(hours=7, minutes=13)  # lands on every hour of the day over the year


@pytest.mark.parametrize("day, hours", [("2027-03-13", 23), ("2027-11-06", 25), ("2027-06-01", 24)])
def test_study_days_around_daylight_saving_are_23_or_25_hours(day, hours):
    moment = local(f"{day} 12:00")
    assert srs.next_study_day(moment, LA) - srs.study_day_start(moment, LA) == timedelta(hours=hours)


def test_study_day_start_is_4am_local_in_utc():
    start = srs.study_day_start(local("2027-01-05 13:00", TOKYO), TOKYO)
    assert start == local("2027-01-05 04:00", TOKYO) and start.tzinfo == UTC


def test_the_students_zone_decides_the_day_not_the_servers(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    moment = local("2027-01-05 02:00", TOKYO)  # 2am in Tokyo, still the evening before there
    assert srs.study_date(moment, TOKYO).isoformat() == "2027-01-04"
    assert srs.study_date(moment).isoformat() == "2027-01-04"  # server: 9am Jan 4 in Los Angeles
    assert srs.next_study_day(moment, TOKYO) == local("2027-01-05 04:00", TOKYO)


def test_no_zone_means_the_servers(settings):
    settings.TIME_ZONE = "Asia/Tokyo"
    moment = local("2027-01-05 03:00", TOKYO)
    assert srs.next_study_day(moment) == local("2027-01-05 04:00", TOKYO)


def test_two_got_its_graduate_a_new_card_to_the_next_study_day():
    when = local("2027-01-05 21:00")
    card = srs.review(srs.FSRSCard(), GOT_IT, when, zone=LA).card
    assert card.state == State.Learning and card.due - when == timedelta(minutes=10)
    card = srs.review(card, GOT_IT, when, zone=LA).card
    assert card.state == State.Review and card.due == local("2027-01-06 04:00")


def test_graduating_just_before_4am_is_due_at_4am():
    when = local("2027-01-05 03:50")
    card = srs.review(srs.review(srs.FSRSCard(), GOT_IT, when, zone=LA).card, GOT_IT, when, zone=LA).card
    assert card.state == State.Review and card.due == local("2027-01-05 04:00")


def test_forgot_on_a_new_card_comes_back_in_a_minute():
    when = local("2027-01-05 21:00")
    result = srs.review(srs.FSRSCard(), FORGOT, when, zone=LA)
    assert result.card.state == State.Learning and result.card.due - when == timedelta(minutes=1)


def test_a_first_review_has_no_retrievability_or_before_values():
    result = srs.review(srs.FSRSCard(), GOT_IT, local("2027-01-05 21:00"))
    assert (result.retrievability, result.stability_before, result.difficulty_before) == (None, None, None)


def test_later_reviews_log_the_before_values_and_a_recall_chance():
    when = local("2027-01-05 21:00")
    first = srs.review(srs.FSRSCard(), GOT_IT, when).card
    result = srs.review(first, GOT_IT, when + timedelta(minutes=10))
    assert result.stability_before == first.stability and result.difficulty_before == first.difficulty
    assert 0 < result.retrievability <= 1


def test_first_day_cap_never_pushes_a_due_date_later():
    when = local("2027-01-05 21:00")
    soon = srs.FSRSCard(state=State.Review, due=when + timedelta(hours=2))
    assert srs.first_day_cap(True, soon, when, LA).due == when + timedelta(hours=2)


def test_first_day_cap_leaves_cards_that_were_not_learning():
    when = local("2027-01-05 21:00")
    far = srs.FSRSCard(state=State.Review, due=when + timedelta(days=9))
    assert srs.first_day_cap(False, far, when, LA).due == when + timedelta(days=9)


def test_retrievability_now_needs_a_review_first():
    never = SimpleNamespace(stability=None, last_reviewed_at=None)
    assert srs.retrievability_now(never, datetime.now(UTC)) is None


def test_retrievability_falls_over_time():
    when = local("2027-01-05 21:00")
    card = srs.review(srs.review(srs.FSRSCard(), GOT_IT, when).card, GOT_IT, when).card
    state = SimpleNamespace(fsrs_state=card.state.value, step=card.step, stability=card.stability,
                            difficulty=card.difficulty, due_at=card.due, last_reviewed_at=when)
    soon, later = (srs.retrievability_now(state, when + timedelta(days=d)) for d in (1, 30))
    assert 1 > soon > later > 0


def test_fuzz_follows_the_setting(settings):
    settings.FSRS_FUZZ = True
    assert srs.get_scheduler().enable_fuzzing is True
    assert srs.get_scheduler(fuzz=False).enable_fuzzing is False


def test_desired_retention_and_parameters_reach_the_scheduler(settings):
    settings.FSRS_DESIRED_RETENTION = 0.8
    params = tuple(srs.get_scheduler(fuzz=False).parameters)
    srs._scheduler.cache_clear()
    settings.FSRS_PARAMETERS = tuple(round(p * 1.01, 4) for p in params)
    scheduler = srs.get_scheduler(fuzz=False)
    assert scheduler.desired_retention == 0.8 and tuple(scheduler.parameters) == settings.FSRS_PARAMETERS


def test_lower_retention_spaces_reviews_further_apart(settings):
    def gap():
        srs._scheduler.cache_clear()
        when = local("2027-01-05 21:00")
        card = srs.review(srs.review(srs.FSRSCard(), GOT_IT, when).card, GOT_IT, when).card
        return srs.review(card, GOT_IT, card.due).card.due - card.due
    settings.FSRS_DESIRED_RETENTION = 0.95
    strict = gap()
    settings.FSRS_DESIRED_RETENTION = 0.8
    assert gap() > strict


def test_to_fsrs_round_trips_a_stored_state():
    when = local("2027-01-05 21:00")
    card = srs.to_fsrs(2, None, 5.5, 4.2, when + timedelta(days=5), when)
    assert (card.state, card.stability, card.difficulty, card.due, card.last_review) == \
        (State.Review, 5.5, 4.2, when + timedelta(days=5), when)
