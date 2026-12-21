"""Which study buttons lead the home page (flashcards/home_hero.py)."""

from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.template.loader import render_to_string
from django.utils import timezone

from flashcards.home_hero import BOTH, DONE, NEW_ONLY, HomeHero
from flashcards.models import CardState, Deck, DeckEnrollment
from flashcards.next_reviews import NOTHING_YET
from flashcards.services import study_summary

pytestmark = pytest.mark.django_db
User = get_user_model()
LEARNED = CardState.FSRSState.REVIEW


@pytest.fixture
def learner():
    return User.objects.create_user("mia", email="mia@example.com", password="pw", role=User.Role.LEARNER)


@pytest.fixture
def deck(learner):
    deck = Deck.objects.create(title="Hiragana", is_library=True)
    for n in range(12):
        deck.cards.create(front=f"card {n}", back="b", position=n)
    DeckEnrollment.objects.create(student=learner, deck=deck)
    return deck


def learn(learner, deck, count, due_in=timedelta(days=1)):
    for card in deck.cards.order_by("position")[:count]:
        CardState.objects.create(student=learner, card=card, fsrs_state=LEARNED, due_at=timezone.now() + due_in)


def hero(learner) -> HomeHero:
    return HomeHero(learner, study_summary(learner))


def home(client, learner) -> str:
    client.force_login(learner)
    return client.get("/").content.decode()


def test_reviews_due_keeps_both_buttons(learner, deck):
    learn(learner, deck, 3, due_in=-timedelta(hours=1))
    assert hero(learner).layout == BOTH


def test_nothing_due_lets_new_lead(learner, deck):
    learn(learner, deck, 5)
    assert hero(learner).layout == NEW_ONLY


def test_nothing_due_or_new_is_done_for_today(learner, deck):
    learner.new_cards_per_day = 0
    learner.save()
    assert hero(learner).layout == DONE and hero(learner).done_title == "Done for today"


def test_no_decks_says_to_add_one(learner):
    assert hero(learner).layout == DONE and hero(learner).done_title == "Add a deck to get started"


def test_first_cards_label_before_any_card_is_started(learner, deck):
    assert hero(learner).first_cards and hero(learner).new_label == "Start your first cards"


def test_label_counts_new_cards_after_the_free_cards(learner, deck):
    learn(learner, deck, 5)
    assert hero(learner).new_label == f"Learn {study_summary(learner)['new']} new cards"


def test_label_says_card_for_one(learner, deck):
    assert HomeHero(learner, {"new": 1}).new_label == "Start your first cards"
    learn(learner, deck, 1)
    assert HomeHero(learner, {"new": 1}).new_label == "Learn 1 new card"


def test_page_after_free_cards_shows_one_button_and_the_return_line(client, learner, deck):
    learn(learner, deck, 5)
    page = home(client, learner)
    assert "today-main" in page and "5 cards saved, back for review tomorrow" in page
    assert "?mode=review" not in page


def test_page_for_a_brand_new_learner(client, learner, deck):
    page = home(client, learner)
    assert "Start your first cards" in page and NOTHING_YET.capitalize() in page


def test_page_with_reviews_due_keeps_the_review_button(client, learner, deck):
    learn(learner, deck, 3, due_in=-timedelta(hours=1))
    page = home(client, learner)
    assert "Start today's cards" in page and "?mode=review" in page and "?mode=new" not in page
    assert "3 reviews</span>" in page and "Reviews first, then new cards" in page


def test_page_done_for_today(client, learner, deck):
    learner.new_cards_per_day = 0
    learner.save()
    page = home(client, learner)
    assert "Done for today" in page and "new cards are paused" in page and "?mode=" not in page


def test_plan_says_reviews_then_new_cards(learner):
    assert HomeHero(learner, {"due": 1, "new": 0, "deck_count": 1}).plan == "Cards you've learned, due again"
    assert HomeHero(learner, {"due": 12, "new": 1, "deck_count": 1}).plan == "Reviews first, then new cards"


def test_plan_names_the_decks_when_there_are_several(learner):
    summary = {"due": 3, "new": 10, "deck_count": 2}
    assert HomeHero(learner, summary).plan == "Reviews first, then new cards · from your 2 decks"


def test_the_title_counts_reviews_and_new_cards_apart(client, learner, deck):
    """Two counts in the two modes' colours, not one total: they are two kinds of session."""
    learn(learner, deck, 1, due_in=-timedelta(hours=1))
    page = home(client, learner)
    assert '<span class="today-count">1 review</span>' in page
    assert '<span class="today-count is-new-count">' in page and " new</span>" in page


def test_one_deck_does_not_mention_mixing(client, learner, deck):
    assert "mixed together" not in home(client, learner)


def test_two_decks_say_their_cards_are_mixed(client, learner, deck):
    DeckEnrollment.objects.create(student=learner, deck=Deck.objects.create(title="Katakana", is_library=True))
    learn(learner, deck, 2)
    assert "Learn something new, mixed from your 2 decks." in home(client, learner)


def test_both_counts_sit_together_on_their_own_line_under_the_title():
    html = render_to_string("dashboard/_hero_both.html", {"summary": {"due": 16, "new": 10}, "hero": {"plan": "x"}})
    title, counts = html.split('<p class="today-title">')[1].split("</p>", 1)
    assert title == "Today's cards" and counts.lstrip().startswith('<p class="today-counts">')
    assert '<span class="today-count">16 reviews</span><span class="today-count is-new-count">10 new</span>' in counts
