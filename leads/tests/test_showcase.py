import pytest

from flashcards.models import Deck
from leads.showcase import FALLBACK, demo_cards, library_decks

pytestmark = pytest.mark.django_db


def make_deck(title, default=False, cards=3, library=True):
    deck = Deck.objects.create(title=title, is_library=library, is_default=default, category="Kana")
    for n in range(cards):
        deck.cards.create(front=f"{title}{n}", back=str(n), position=n)
    return deck


def test_library_decks_count_active_cards_and_put_the_default_first():
    make_deck("Katakana", cards=2)
    hiragana = make_deck("Hiragana", default=True, cards=3)
    hiragana.cards.filter(position=0).update(is_active=False)
    make_deck("Mine", library=False)
    decks = list(library_decks())
    assert [d.title for d in decks] == ["Hiragana", "Katakana"] and decks[0].card_count == 2


def test_demo_cards_come_from_the_default_deck_in_order():
    make_deck("Hiragana", default=True, cards=6)
    assert [c.front for c in demo_cards()] == ["Hiragana0", "Hiragana1", "Hiragana2", "Hiragana3"]


def test_demo_cards_fall_back_when_there_are_no_decks():
    assert [(c.front, c.back) for c in demo_cards()] == list(FALLBACK)
