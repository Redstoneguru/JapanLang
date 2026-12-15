"""Study milestones worth a "well done" from the tutor, checked when a learner finishes a session.
Each is congratulated once (NudgeState.milestones remembers which)."""

from datetime import datetime

from dashboard.stats import current_streak
from flashcards.models import Card, CardState, Deck, Review

STREAK_DAYS = 7
STREAK, DEFAULT_DECK, KATAKANA = "streak-7", "default-deck-started", "first-katakana"


def _default_decks():
    return Deck.objects.filter(is_library=True, is_default=True)


def _started_default_deck(user) -> bool:
    """Every active card of the starting deck(s) (Hiragana) has been studied at least once."""
    cards = Card.objects.filter(deck__in=_default_decks(), is_active=True)
    total = cards.count()
    return total > 0 and CardState.objects.filter(student=user, card__in=cards).count() >= total


def _studied_katakana(user) -> bool:
    return Review.objects.filter(student=user, deck__is_library=True, deck__title__iexact="Katakana").exists()


def _checks(user, now: datetime) -> dict:
    """Milestone → whether it's reached, most impressive first (checked lazily)."""
    return {
        STREAK: lambda: current_streak(user, now) >= STREAK_DAYS,
        DEFAULT_DECK: lambda: _started_default_deck(user),
        KATAKANA: lambda: _studied_katakana(user),
    }


def new_milestone(user, now: datetime, already: list[str]) -> str:
    """The first milestone they've reached but haven't been congratulated on, or ""."""
    return next((name for name, check in _checks(user, now).items() if name not in already and check()), "")


def message(name: str) -> str:
    deck = _default_decks().first()
    return {
        STREAK: f"🔥 {STREAK_DAYS} days in a row! That's how Japanese sticks.",
        DEFAULT_DECK: f"You've started every {deck.title if deck else 'starter'} card!",
        KATAKANA: "Your first Katakana session, nice!",
    }[name]
