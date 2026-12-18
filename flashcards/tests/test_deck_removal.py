"""Deleting a deck keeps everyone's study history when anyone studied it (Deck.remove)."""

import pytest

from flashcards.models import Deck, Review

from .helpers import api_for, learn, make_deck, make_user

pytestmark = pytest.mark.django_db


def test_a_library_deck_students_studied_is_hidden_not_deleted():
    mia, tutor = make_user(), make_user("sensei", role="tutor")
    deck = make_deck("Kanji", 1, enroll=mia)
    learn(mia, deck.cards.get())
    assert api_for(tutor).delete(f"/api/decks/{deck.pk}/").status_code == 204
    assert not Deck.objects.filter(pk=deck.pk).exists() and Deck.all_objects.filter(pk=deck.pk).exists()
    assert Review.objects.filter(deck_id=deck.pk).count() == 2


def test_hidden_decks_leave_lists_sessions_and_the_deck_cap():
    mia = make_user()
    deck = make_deck("Mine", 1, owner=mia, enroll=mia)
    learn(mia, deck.cards.get())
    deck.remove()
    assert mia.decks.count() == 0 and not api_for(mia).get("/api/decks/").json()
    assert api_for(mia).post("/api/study/", {"mode": "review"}, format="json").json()["cards"] == []


def test_review_history_still_names_a_hidden_deck():
    mia = make_user()
    deck = make_deck("Old deck", 1, owner=mia, enroll=mia)
    learn(mia, deck.cards.get())
    deck.remove()
    assert Review.objects.select_related("deck").first().deck.title == "Old deck"
