"""The "Coming up" chart: reviews due on each of the next 7 study days (flashcards/review_forecast.py)."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model

from flashcards.models import CardState, Deck, DeckEnrollment
from flashcards.review_forecast import DAYS, ReviewForecast

pytestmark = pytest.mark.django_db
User = get_user_model()
UTC = ZoneInfo("UTC")
NOW = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)  # Saturday noon; tomorrow starts Sunday 4am
TOMORROW = datetime(2026, 12, 20, 4, 0, tzinfo=UTC)


@pytest.fixture
def student():
    user = User.objects.create_user("kai", email="kai@example.com", password="pw", time_zone="UTC")
    return user


@pytest.fixture
def deck(student):
    deck = Deck.objects.create(title="Hiragana", is_library=True)
    DeckEnrollment.objects.create(student=student, deck=deck)
    return deck


def due(student, deck, when, state=CardState.FSRSState.REVIEW):
    card = deck.cards.create(front=f"card {deck.cards.count()}", back="b")
    CardState.objects.create(student=student, card=card, fsrs_state=state, due_at=when)


def forecast(student) -> ReviewForecast:
    return ReviewForecast(student, now=NOW)


def test_seven_days_starting_tomorrow(student, deck):
    labels = [bar["label"] for bar in forecast(student).days]
    assert len(labels) == DAYS and labels == ["Tmrw", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"]


def test_counts_each_day_and_scales_to_the_busiest(student, deck):
    for when in [TOMORROW, TOMORROW + timedelta(hours=5), TOMORROW + timedelta(days=2)]:
        due(student, deck, when)
    bars = forecast(student).days
    assert [b["count"] for b in bars[:3]] == [2, 0, 1]
    assert [b["height"] for b in bars[:3]] == [100, 0, 50]


def test_today_and_later_days_are_left_out(student, deck):
    due(student, deck, NOW + timedelta(hours=2))  # later today: on the study card's day
    due(student, deck, TOMORROW + timedelta(days=DAYS))  # the 8th day
    assert forecast(student).total == 0


def test_a_review_just_before_4am_belongs_to_the_day_before(student, deck):
    due(student, deck, TOMORROW + timedelta(days=1, minutes=-1))  # Monday 3:59am
    assert [b["count"] for b in forecast(student).days[:2]] == [1, 0]


def test_cards_still_being_learned_are_not_counted(student, deck):
    due(student, deck, TOMORROW, state=CardState.FSRSState.LEARNING)
    assert forecast(student).total == 0


def test_screen_reader_summary_lists_every_day(student, deck):
    due(student, deck, TOMORROW)
    assert forecast(student).summary.startswith("Tmrw 1, Mon 0, Tue 0")


def test_home_page_shows_the_chart_when_reviews_are_coming(client, student, deck):
    due(student, deck, datetime.now(UTC) + timedelta(days=2))
    client.force_login(student)
    page = client.get("/").content.decode()
    assert 'class="forecast" role="img"' in page and page.count('class="fc-col"') == DAYS


def test_with_reviews_due_now_the_tile_counts_only_the_week_ahead(client, student, deck):
    now = datetime.now(UTC)
    due(student, deck, now - timedelta(hours=1))  # due now: on the study card, not in "Coming up"
    due(student, deck, now + timedelta(days=2))
    client.force_login(student)
    assert "1 more review over the next 7 days" in client.get("/").content.decode()
