"""The end of a Review session offers the new cards next, so the home page needs only one button."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from flashcards.models import CardState, Deck, DeckEnrollment

pytestmark = pytest.mark.django_db
User = get_user_model()
KEEP_GOING = "Keep going: learn"


@pytest.fixture
def learner(client):
    user = User.objects.create_user("mia", email="mia@example.com", password="pw", role=User.Role.LEARNER)
    client.force_login(user)
    return user


@pytest.fixture
def deck(learner):
    deck = Deck.objects.create(title="Hiragana", is_library=True)
    for n in range(6):
        deck.cards.create(front=f"card {n}", back="b", position=n)
    DeckEnrollment.objects.create(student=learner, deck=deck)
    return deck


def make_due(learner, deck, count):
    for card in deck.cards.order_by("position")[:count]:
        CardState.objects.create(student=learner, card=card, fsrs_state=CardState.FSRSState.REVIEW,
                                 due_at=timezone.now() - timedelta(hours=1))


def page(client, mode) -> str:
    return client.get(f"/study/?mode={mode}").content.decode()


def test_review_session_offers_the_new_cards_next(client, learner, deck):
    make_due(learner, deck, 2)
    assert f"{KEEP_GOING} 4 new cards" in page(client, "review")


def test_review_session_without_new_cards_just_goes_home(client, learner, deck):
    learner.new_cards_per_day = 0
    learner.save()
    assert KEEP_GOING not in page(client, "review") and "btn primary" in page(client, "review")


def test_new_session_does_not_offer_more_new_cards(client, learner, deck):
    assert KEEP_GOING not in page(client, "new")
