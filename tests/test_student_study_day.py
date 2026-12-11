"""The study day starts at 4am on each student's own clock, wherever they are."""

from datetime import UTC, datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client

from dashboard.stats import student_stats
from flashcards import services, srs
from flashcards.models import CardState, Deck, StudySession

User = get_user_model()
pytestmark = pytest.mark.django_db(transaction=True)

SERVER = ZoneInfo("America/Los_Angeles")
TOKYO = ZoneInfo("Asia/Tokyo")


@pytest.fixture(autouse=True)
def server_in_la(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    settings.FSRS_FUZZ = False


@pytest.fixture
def student():
    return User.objects.create_user("aiko", password="pw-12345-x", role="student", time_zone="Asia/Tokyo")


@pytest.fixture
def tutor():
    return User.objects.create_user("sensei", password="pw-12345-x", role="tutor")


@pytest.fixture
def cards():
    call_command("seed_decks", stdout=open("/dev/null", "w"))
    return list(Deck.objects.get(title="Hiragana").cards.all()[:3])


def tokyo(*args):
    return datetime(*args, tzinfo=TOKYO).astimezone(UTC)


def at(when):
    return patch("flashcards.services.timezone.now", return_value=when)


def test_study_zone_falls_back_to_the_server_zone(student):
    assert student.study_zone == TOKYO
    student.time_zone = ""
    assert student.study_zone == SERVER


def test_daily_limit_resets_at_4am_where_the_student_is(student, cards):
    student.new_cards_per_day = 2
    student.save()
    with at(tokyo(2027, 1, 4, 23, 30)):
        services.record_review(student, cards[0], 3)
        services.record_review(student, cards[1], 3)
    with at(tokyo(2027, 1, 5, 3, 59)):  # still Monday in Tokyo
        assert services.new_allowance_today(student) == 0
    with at(tokyo(2027, 1, 5, 4, 0)):  # 4am Tokyo, though it's still Monday in LA
        assert services.new_allowance_today(student) == 2


def learn(student, card, first):
    with at(first):
        services.record_review(student, card, 3)
    state = CardState.objects.get(student=student, card=card)
    with at(state.due_at):
        services.record_review(student, card, 3)
    state.refresh_from_db()
    return state


def test_learned_card_is_due_at_4am_on_the_students_clock(student, cards):
    state = learn(student, cards[0], tokyo(2027, 1, 4, 20, 0))
    assert state.due_at == tokyo(2027, 1, 5, 4, 0)


def test_rebuild_keeps_the_students_4am(student, cards):
    learn(student, cards[0], tokyo(2027, 1, 4, 20, 0))
    call_command("rebuild_schedules", stdout=open("/dev/null", "w"))
    assert CardState.objects.get(student=student, card=cards[0]).due_at == tokyo(2027, 1, 5, 4, 0)


def test_next_study_day_in_a_given_zone():
    assert srs.next_study_day(tokyo(2027, 1, 5, 2, 0), TOKYO) == tokyo(2027, 1, 5, 4, 0)


def start_studying(client, zone_name):
    return client.post("/api/study/", {"mode": "review", "time_zone": zone_name}, content_type="application/json")


def test_starting_a_session_updates_the_students_zone(student, cards):
    c = Client()
    c.force_login(student)
    assert start_studying(c, "Europe/London").status_code == 200
    student.refresh_from_db()
    assert student.time_zone == "Europe/London"
    start_studying(c, "Not/AZone")
    student.refresh_from_db()
    assert student.time_zone == "Europe/London"


def test_viewing_as_the_student_keeps_their_zone(tutor, student, cards):
    c = Client()
    c.force_login(tutor)
    c.post(f"/students/{student.pk}/impersonate/")
    start_studying(c, "America/Chicago")
    student.refresh_from_db()
    assert student.time_zone == "Asia/Tokyo"


# ---------- stats count the student's study days ----------
def answer(student, card, when):
    with at(when):
        session = StudySession.objects.create(student=student, mode=StudySession.Mode.REVIEW)
        StudySession.objects.filter(pk=session.pk).update(started_at=when)
        services.record_review(student, card, 3, session=session)


def stats_at(student, when):
    with patch("dashboard.stats.timezone.now", return_value=when):
        return student_stats(student, days=7)


def test_stats_days_run_from_4am_on_the_students_clock(student, cards):
    answer(student, cards[0], tokyo(2027, 1, 4, 23, 0))  # Monday evening in Tokyo
    answer(student, cards[1], tokyo(2027, 1, 5, 1, 0))  # 1am: still Monday
    answer(student, cards[2], tokyo(2027, 1, 5, 20, 0))  # Tuesday
    stats = stats_at(student, tokyo(2027, 1, 5, 21, 0))
    assert [(d["date"], d["reviews"]) for d in stats["daily"][-2:]] == [("2027-01-04", 2), ("2027-01-05", 1)]
    assert stats["daily"][-2]["minutes"] > 0
    assert stats["summary"]["streak"] == 2


def test_streak_survives_until_4am_the_students_next_day(student, cards):
    answer(student, cards[0], tokyo(2027, 1, 4, 20, 0))
    assert stats_at(student, tokyo(2027, 1, 6, 3, 59))["summary"]["streak"] == 1  # still Tuesday: yesterday counts
    assert stats_at(student, tokyo(2027, 1, 6, 4, 0))["summary"]["streak"] == 0  # Wednesday: missed Tuesday


def test_study_date():
    assert srs.study_date(tokyo(2027, 1, 5, 3, 59), TOKYO).isoformat() == "2027-01-04"
    assert srs.study_date(tokyo(2027, 1, 5, 4, 0), TOKYO).isoformat() == "2027-01-05"
