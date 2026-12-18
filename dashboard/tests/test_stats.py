from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from dashboard.stats import current_streak, flashcard_summary
from flashcards.models import CardState, Deck, Review

pytestmark = pytest.mark.django_db
NOW = timezone.now()


@pytest.fixture
def learner():
    return get_user_model().objects.create_user("mia", email="mia@example.com", password="pw", role="learner")


@pytest.fixture
def card():
    return Deck.objects.create(title="Hiragana", is_library=True).cards.create(front="あ", back="a")


def studied(user, card, days_ago):
    Review.objects.create(student=user, card=card, deck=card.deck, rating=Review.Rating.GOOD,
                          reviewed_at=NOW - timedelta(days=days_ago))


def test_no_study_is_no_streak(learner):
    assert current_streak(learner, NOW) == 0


def test_days_in_a_row_ending_today(learner, card):
    for days_ago in (0, 1, 2):
        studied(learner, card, days_ago)
    assert current_streak(learner, NOW) == 3


def test_a_gap_ends_the_streak(learner, card):
    for days_ago in (1, 3, 4):
        studied(learner, card, days_ago)
    assert current_streak(learner, NOW) == 1  # yesterday still counts until today is over


def test_flashcard_summary_of_someone_who_hasnt_studied(learner):
    assert flashcard_summary(learner) == {"learned": 0, "reviews_7d": 0, "last_studied": None}


def test_flashcard_summary_counts_learned_cards_and_this_weeks_reviews(learner, card):
    studied(learner, card, days_ago=1)
    studied(learner, card, days_ago=10)
    CardState.objects.create(student=learner, card=card, fsrs_state=CardState.FSRSState.REVIEW)
    summary = flashcard_summary(learner)
    assert summary["learned"] == 1 and summary["reviews_7d"] == 1
    assert summary["last_studied"] == NOW - timedelta(days=1)


def test_the_progress_page_says_its_loading_until_the_numbers_arrive(learner, client):
    client.force_login(learner)
    page = client.get("/progress/").content.decode()
    assert 'id="stats-status" role="status">Loading study activity…' in page
    assert "Couldn&#x27;t load the study activity" in page or "Couldn't load the study activity" in page
