"""The home page's activity grid (dashboard/activity_grid.py)."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.contrib.auth import get_user_model

from dashboard.activity_grid import WEEKS, ActivityGrid
from flashcards.models import Deck, Review

pytestmark = pytest.mark.django_db
User = get_user_model()
UTC = ZoneInfo("UTC")
NOW = datetime(2026, 12, 19, 12, 0, tzinfo=UTC)  # a Saturday, noon


@pytest.fixture
def student():
    user = User.objects.create_user("kai", email="kai@example.com", password="pw")
    user.time_zone = "UTC"
    user.save()
    return user


@pytest.fixture
def card():
    return Deck.objects.create(title="Hiragana", is_library=True).cards.create(front="あ", back="a")


def review(student, card, days_ago, count=1):
    for _ in range(count):
        Review.objects.create(student=student, card=card, deck=card.deck, rating=Review.Rating.GOOD,
                              reviewed_at=NOW - timedelta(days=days_ago))


def grid(student) -> ActivityGrid:
    return ActivityGrid(student, now=NOW)


def test_sixteen_full_weeks_starting_on_a_sunday(student):
    cells = grid(student).cells
    assert len(cells) == WEEKS * 7 and cells[0]["day"].weekday() == 6
    assert cells[-1]["day"] == NOW.date() and cells[-1]["today"]


def test_days_after_today_are_blank(student):
    with_sunday = ActivityGrid(student, now=NOW + timedelta(days=1))
    assert [c["future"] for c in with_sunday.cells[-7:]] == [False] + [True] * 6


def test_shades_follow_how_much_was_studied(student, card):
    for days_ago, count in [(1, 1), (2, 10), (3, 25), (4, 50)]:
        review(student, card, days_ago, count)
    shades = {c["count"]: c["shade"] for c in grid(student).cells}
    assert shades == {0: 0, 1: 1, 10: 2, 25: 3, 50: 4}


def test_a_review_before_4am_counts_for_the_evening_before(student, card):
    Review.objects.create(student=student, card=card, deck=card.deck, rating=Review.Rating.GOOD,
                          reviewed_at=datetime(2026, 12, 19, 3, 30, tzinfo=UTC))
    assert grid(student).counts == {NOW.date() - timedelta(days=1): 1}


def test_older_reviews_are_left_out(student, card):
    review(student, card, WEEKS * 7 + 3)
    assert grid(student).days_studied == 0


def test_caption_for_someone_who_has_never_studied(student):
    assert grid(student).caption == "Study today to start your streak"


def test_caption_once_today_is_done(student, card):
    review(student, card, 0)
    review(student, card, 1)
    assert grid(student).caption == "🔥 2-day streak · 2 days studied"


def test_caption_asks_to_keep_the_streak_going(student, card):
    review(student, card, 1)
    assert grid(student).caption == "🔥 1-day streak · study today to keep it going"


def test_caption_after_a_break_offers_a_fresh_start(student, card):
    review(student, card, 5)
    assert grid(student).caption == "Welcome back: start a new run today · 1 day studied"


def test_my_progress_shows_the_grid(client, student):
    client.force_login(student)
    page = client.get("/progress/").content.decode()
    assert 'class="activity-grid" role="img"' in page and page.count('<span class="day s') == WEEKS * 7 + 5  # + legend
    assert "{#" not in page


def test_the_home_page_no_longer_has_the_grid(client, student):
    client.force_login(student)
    assert "activity-grid" not in client.get("/").content.decode()


def test_a_month_is_named_above_the_week_holding_its_first_day(student):
    labels = {w["label"]: w["days"] for w in grid(student).weeks if w["label"]}
    assert set(labels) == {"Jul", "Aug", "Sep", "Oct", "Nov", "Dec"}
    assert any(c["day"].day == 1 and c["day"].month == 12 for c in labels["Dec"])


def test_weeks_are_seven_days_each(student):
    weeks = grid(student).weeks
    assert len(weeks) == WEEKS and all(len(w["days"]) == 7 for w in weeks)
