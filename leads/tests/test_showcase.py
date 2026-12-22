import pytest

from flashcards.models import Deck
from leads.showcase import DEMO_SIZE, FALLBACK, demo_cards, library_decks

pytestmark = pytest.mark.django_db


def make_deck(title, default=False, cards=3, library=True, fronts=None):
    deck = Deck.objects.create(title=title, is_library=library, is_default=default, category="Kana")
    for n, front in enumerate(fronts or [f"{title}{n}" for n in range(cards)]):
        deck.cards.create(front=front, back=str(n), position=n)
    return deck


def test_library_decks_count_active_cards_and_put_the_default_first():
    make_deck("Katakana", cards=2)
    hiragana = make_deck("Hiragana", default=True, cards=3)
    hiragana.cards.filter(position=0).update(is_active=False)
    make_deck("Mine", library=False)
    decks = list(library_decks())
    assert [d.title for d in decks] == ["Hiragana", "Katakana"] and decks[0].card_count == 2


def test_demo_cards_take_one_card_from_each_deck_default_first():
    make_deck("Katakana", fronts=["ア", "イ"])
    make_deck("Hiragana", default=True, fronts=["あ", "い"])
    assert [c.front for c in demo_cards()] == ["あ", "ア"]


def test_demo_cards_stop_at_the_demo_size():
    for n in range(DEMO_SIZE + 1):
        make_deck(f"Deck {n}", fronts=["字"])
    assert len(demo_cards()) == DEMO_SIZE


def test_each_deck_shows_its_shortest_card_of_the_first_few():
    make_deck("Phrases", fronts=["おはようございます", "はい", "こんにちは"])
    assert [c.front for c in demo_cards()] == ["はい"]


def test_a_deck_with_no_active_cards_is_skipped():
    empty = make_deck("Empty", default=True, fronts=["空"])
    empty.cards.update(is_active=False)
    make_deck("Kana", fronts=["か"])
    assert [c.front for c in demo_cards()] == ["か"]


def test_demo_cards_fall_back_when_there_are_no_decks():
    assert [(c.front, c.back) for c in demo_cards()] == list(FALLBACK)
