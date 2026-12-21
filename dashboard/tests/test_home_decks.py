"""The home page's "My decks" box: a few decks, the ones that need you first, and a link to the rest."""

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import User
from dashboard.home_decks import HomeDecks
from flashcards.models import CardState, Deck, DeckEnrollment

pytestmark = pytest.mark.django_db


@pytest.fixture
def student():
    return User.objects.create_user("kai", email="kai@example.com", password="pw", role=User.Role.STUDENT)


def add_deck(student, title, cards=2):
    deck = Deck.objects.create(title=title, is_library=True)
    for n in range(cards):
        deck.cards.create(front=f"{title} {n}", back="b", position=n)
    DeckEnrollment.objects.create(student=student, deck=deck)
    return deck


def study(student, deck, days_ago, due=False):
    now = timezone.now()
    due_at = now - timedelta(hours=1) if due else now + timedelta(days=3)
    CardState.objects.create(student=student, card=deck.cards.first(), fsrs_state=CardState.FSRSState.REVIEW,
                             last_reviewed_at=now - timedelta(days=days_ago), due_at=due_at)


def titles(student):
    return [row["deck"].title for row in HomeDecks(student).shown]


def test_a_few_decks_show_whole_with_nothing_hidden(student):
    for title in ("A", "B", "C"):
        add_deck(student, title)
    home = HomeDecks(student)
    assert titles(student) == ["A", "B", "C"] and home.total == 3 and home.hidden == 0


def test_only_five_show_and_the_rest_are_counted(student):
    for n in range(8):
        add_deck(student, f"Deck {n}")
    home = HomeDecks(student)
    assert len(home.shown) == 5 and home.total == 8 and home.hidden == 3


def test_decks_with_reviews_due_come_first(student):
    old, due = add_deck(student, "Old"), add_deck(student, "Due")
    study(student, old, days_ago=1)
    study(student, due, days_ago=9, due=True)
    assert titles(student)[0] == "Due"


def test_then_the_most_recently_studied_then_never_studied(student):
    never, last_week, yesterday = add_deck(student, "Never"), add_deck(student, "Last week"), add_deck(student, "Yesterday")
    study(student, last_week, days_ago=7)
    study(student, yesterday, days_ago=1)
    assert titles(student) == ["Yesterday", "Last week", "Never"]


def test_another_students_studying_doesnt_count(student):
    other = User.objects.create_user("mia", email="mia@example.com", password="pw", role=User.Role.STUDENT)
    first, second = add_deck(student, "First"), add_deck(student, "Second")
    study(other, second, days_ago=0)
    assert titles(student) == ["First", "Second"]
