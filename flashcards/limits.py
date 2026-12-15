"""Caps on what one account can store. Anyone can sign up, so a free account can't fill the
database; the limits are far above what a real learner needs. The tutor has none."""

from rest_framework.exceptions import ValidationError

MAX_DECKS = 50
MAX_CARDS_PER_DECK = 2000
TOO_MANY_DECKS = f"You can have up to {MAX_DECKS} decks of your own. Delete one you no longer use to make another."
TOO_MANY_CARDS = f"A deck can hold up to {MAX_CARDS_PER_DECK} cards. Split the rest into another deck."


def may_make_deck(user) -> bool:
    return user.is_tutor or user.decks.count() < MAX_DECKS


def require_deck_room(user) -> None:
    if not may_make_deck(user):
        raise ValidationError({"detail": TOO_MANY_DECKS})


def require_card_room(user, count: int) -> None:
    if not user.is_tutor and count > MAX_CARDS_PER_DECK:
        raise ValidationError({"detail": TOO_MANY_CARDS})
