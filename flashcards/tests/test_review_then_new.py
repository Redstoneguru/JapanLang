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


# ---------- straight on from reviews to new cards, and which kind of session it is ----------
CONTINUE = 'data-continue="/study/?mode=new"'


def test_a_review_session_with_new_cards_waiting_runs_straight_on_to_them(client, learner, deck):
    make_due(learner, deck, 2)
    assert CONTINUE in page(client, "review")


def test_no_new_cards_waiting_means_no_running_on(client, learner, deck):
    learner.new_cards_per_day = 0
    learner.save()
    make_due(learner, deck, 2)
    assert CONTINUE not in page(client, "review")


def test_the_new_session_after_reviews_says_reviews_are_done(client, learner, deck):
    html = client.get("/study/?mode=new&reviewed=12").content.decode()
    assert 'id="mode-switch"' in html and "12 reviews done" in html and "Now: new cards." in html


@pytest.mark.parametrize("query", ["mode=new", "mode=new&reviewed=abc", "mode=new&reviewed=0", "mode=review&reviewed=5"])
def test_no_reviews_done_line_otherwise(client, learner, deck, query):
    make_due(learner, deck, 1)
    assert 'id="mode-switch"' not in client.get(f"/study/?{query}").content.decode()


@pytest.mark.parametrize("mode, chip, wrap", [("review", "復習", "mode-review"), ("new", "新", "mode-new")])
def test_each_session_names_its_kind_in_its_colour(client, learner, deck, mode, chip, wrap):
    make_due(learner, deck, 1)
    html = page(client, mode)
    assert f'class="study-wrap {wrap}"' in html and f'aria-hidden="true">{chip}</span>' in html


@pytest.mark.parametrize("query, marked", [("mode=new&reviewed=3", True), ("mode=new", False), ("mode=review", False)])
def test_only_a_new_session_after_reviews_is_marked_to_keep_the_orange_results(client, learner, deck, query, marked):
    """app.css colours the results blue for New cards on their own; .after-reviews keeps them vermilion."""
    make_due(learner, deck, 1)
    assert ("after-reviews" in client.get(f"/study/?{query}").content.decode()) == marked
