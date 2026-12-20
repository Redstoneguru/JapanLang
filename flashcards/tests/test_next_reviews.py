"""The home page's Review tile when nothing is due: when learned cards come back."""

from datetime import datetime, timedelta, timezone as dt_timezone

import pytest
from django.contrib.auth import get_user_model

from flashcards.models import CardState, Deck, DeckEnrollment, Review
from flashcards.next_reviews import NOTHING_YET, NextReviews

pytestmark = pytest.mark.django_db
User = get_user_model()
NOW = datetime(2026, 12, 17, 12, 0, tzinfo=dt_timezone.utc)
LEARNED, LEARNING = CardState.FSRSState.REVIEW, CardState.FSRSState.LEARNING


@pytest.fixture
def learner():
    return User.objects.create_user("mia", email="mia@example.com", password="pw", role=User.Role.LEARNER)


@pytest.fixture
def deck(learner):
    deck = Deck.objects.create(title="Katakana", is_library=True)
    DeckEnrollment.objects.create(student=learner, deck=deck)
    return deck


def state(learner, deck, n, due, fsrs_state=LEARNED):
    card = deck.cards.create(front=f"card {n}", back="b", position=n)
    return CardState.objects.create(student=learner, card=card, fsrs_state=fsrs_state, due_at=due)


def hint(learner) -> str:
    return NextReviews(learner, now=NOW).hint()


def test_nothing_learned_yet(learner, deck):
    assert hint(learner) == NOTHING_YET


def test_first_day_cards_are_called_saved(learner, deck):
    for n in range(5):
        state(learner, deck, n, NOW + timedelta(days=1))
    assert hint(learner) == "5 cards saved, back for review tomorrow"


def test_a_learner_with_earlier_reviews_just_hears_when(learner, deck):
    first = state(learner, deck, 0, NOW + timedelta(days=1))
    Review.objects.create(student=learner, card=first.card, deck=deck, rating=3, reviewed_at=NOW - timedelta(days=3))
    assert hint(learner) == "1 card back for review tomorrow"


def test_counts_only_the_first_day_cards_come_back(learner, deck):
    state(learner, deck, 0, NOW + timedelta(days=3))
    state(learner, deck, 1, NOW + timedelta(days=3, hours=1))
    state(learner, deck, 2, NOW + timedelta(days=6))
    assert hint(learner) == "2 cards saved, back for review in 3 days"


def test_unfinished_new_cards_and_other_decks_do_not_count(learner, deck):
    state(learner, deck, 0, NOW + timedelta(days=1), fsrs_state=LEARNING)
    other = Deck.objects.create(title="Not mine", is_library=True)
    state(learner, other, 1, NOW + timedelta(days=1))
    assert hint(learner) == NOTHING_YET


def test_the_home_page_shows_the_hint_instead_of_all_caught_up(client, learner, deck):
    client.force_login(learner)
    page = client.get("/").content.decode()
    assert NOTHING_YET.capitalize() in page and "all caught up" not in page
