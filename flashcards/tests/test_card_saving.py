"""Saving a deck's cards keeps what has history and deletes what doesn't (flashcards/card_saving.py)."""

import pytest

from flashcards.card_saving import DeckCardSaver
from flashcards.models import Card, CardNote

from .helpers import learn, make_deck, make_user

pytestmark = pytest.mark.django_db


def rows(*fronts):
    return [{"front": f, "back": "b"} for f in fronts]


def test_saving_again_and_again_doesnt_pile_up_rows():
    deck = make_deck("Mine", 0, owner=make_user())
    for n in range(5):
        DeckCardSaver(deck).save(rows(f"a{n}", f"b{n}"))
    assert Card.objects.filter(deck=deck).count() == 2


def test_a_studied_card_is_only_deactivated():
    mia = make_user()
    deck = make_deck("Mine", 1, owner=mia)
    learn(mia, deck.cards.get())
    DeckCardSaver(deck).save([])
    assert deck.cards.get().is_active is False


def test_a_card_with_someones_note_is_only_deactivated():
    mia = make_user()
    deck = make_deck("Library", 1)
    CardNote.save_for(mia, deck.cards.get(), "remember this")
    DeckCardSaver(deck).save([])
    assert deck.cards.get().is_active is False and CardNote.objects.exists()


def test_rows_keep_their_order_and_update_in_place():
    deck = make_deck("Mine", 2, owner=make_user())
    first, second = deck.cards.order_by("position")
    DeckCardSaver(deck).save([{"id": second.pk, "front": "two", "back": "b"}, {"id": first.pk, "front": "one", "back": "b"}])
    assert list(deck.cards.order_by("position").values_list("pk", "front")) == [(second.pk, "two"), (first.pk, "one")]
