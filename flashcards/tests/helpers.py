"""Shared helpers for the flashcard tests: users, decks, API clients and a fake clock."""

from contextlib import contextmanager, nullcontext
from datetime import UTC, datetime
from unittest.mock import patch
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from flashcards import services
from flashcards.models import CardState, Deck, DeckEnrollment, StudySession

User = get_user_model()
FORGOT, HARD, GOT_IT, EASY = 1, 2, 3, 4
LEARNING, LEARNED, RELEARNING = (CardState.FSRSState.LEARNING, CardState.FSRSState.REVIEW,
                                 CardState.FSRSState.RELEARNING)
LA = ZoneInfo("America/Los_Angeles")
TOKYO = ZoneInfo("Asia/Tokyo")


def make_user(name="mia", role="learner", **fields):
    return User.objects.create_user(name, email=f"{name}@example.com", password="pw", role=role, **fields)


def make_deck(title="Vocab", cards=10, owner=None, library=None, enroll=None):
    """A deck of `cards` cards (fronts 'Vocab 0', 'Vocab 1'...), enrolled for `enroll` if given."""
    library = owner is None if library is None else library
    deck = Deck.objects.create(title=title, owner=owner, is_library=library)
    for n in range(cards):
        deck.cards.create(front=f"{title} {n}", back=f"meaning {n}", reading=f"r{n}", position=n)
    if enroll is not None:
        DeckEnrollment.enroll(enroll, deck)
    return deck


def api_for(user) -> APIClient:
    client = APIClient()
    client.force_authenticate(user)
    return client


def local(text: str, zone=LA) -> datetime:
    """'2027-01-05 21:00' on that zone's clock, as a UTC datetime."""
    return datetime.fromisoformat(text).replace(tzinfo=zone).astimezone(UTC)


@contextmanager
def clock(when: datetime):
    """Pretend it's `when` everywhere that asks django.utils.timezone.now()."""
    with patch("django.utils.timezone.now", return_value=when):
        yield


def new_session(student, **fields):
    return StudySession.objects.create(student=student, mode=StudySession.Mode.NEW, **fields)


def learn(student, card, when=None):
    """Two Got its in a New session: the card is learned (due the next study day)."""
    with clock(when) if when else nullcontext():
        session = new_session(student)
        services.record_review(student, card, GOT_IT, session=session)
        services.record_review(student, card, GOT_IT, session=session)


def state_of(student, card) -> CardState:
    return CardState.objects.get(student=student, card=card)
