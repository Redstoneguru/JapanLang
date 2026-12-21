"""The student home page: one study panel first, then a quiet list of decks."""

import pytest
from django.urls import reverse

from accounts.models import User
from flashcards.models import Deck, DeckEnrollment

pytestmark = pytest.mark.django_db


@pytest.fixture
def student():
    return User.objects.create_user("kai", email="kai@example.com", password="pw", role=User.Role.STUDENT)


@pytest.fixture
def deck(student):
    deck = Deck.objects.create(title="Hiragana", is_library=True)
    for n in range(4):
        deck.cards.create(front=f"card {n}", back="b", position=n)
    DeckEnrollment.objects.create(student=student, deck=deck)
    return deck


def home(client, user) -> str:
    client.force_login(user)
    return client.get("/").content.decode()


def test_study_card_comes_before_the_tiles(client, student, deck):
    page = home(client, student)
    assert page.index('class="today') < page.index('class="home-tiles"') < page.index("No lesson booked yet")


def test_tiles_explain_when_cards_come_back(client, student, deck):
    page = home(client, student)
    assert "<h2>Coming up</h2>" in page and "The app plans this, so you don't have to." in page


def test_decks_are_a_list_with_progress_and_no_remove_buttons(client, student, deck):
    page = home(client, student)
    assert 'class="deck-rows"' in page and "0/4</span>" in page
    assert reverse("deck_detail", args=[deck.pk]) in page and reverse("deck_remove", args=[deck.pk]) not in page


def test_no_decks_hides_the_deck_list(client, student):
    page = home(client, student)
    assert "deck-rows" not in page and "Coming up" not in page and "Choose a deck" in page


def test_no_duplicate_progress_button_or_filler_lines(client, student, deck):
    page = home(client, student)
    assert 'class="btn" href="/progress/"' not in page
    assert "Ready when you are" not in page and "change daily limit" not in page



def test_the_page_heading_is_for_screen_readers_only(client, student, deck):
    page = home(client, student)
    assert '<h1 class="sr-only">' in page and "こんにちは" not in page


def test_coming_up_does_not_repeat_the_reviews_due_now(client, student, deck):
    from datetime import timedelta
    from django.utils import timezone
    from flashcards.models import CardState
    CardState.objects.create(student=student, card=deck.cards.first(), fsrs_state=CardState.FSRSState.REVIEW,
                             due_at=timezone.now() - timedelta(hours=1))
    page = home(client, student)
    assert "Nothing else coming up yet" in page and "waiting now" not in page and 'class="forecast"' not in page


def test_many_decks_show_five_and_a_link_to_all(client, student):
    for n in range(7):
        DeckEnrollment.objects.create(student=student, deck=Deck.objects.create(title=f"Deck {n}", is_library=True))
    page = home(client, student)
    assert page.count('?from=home">') == 5 and "See all 7 decks →" in page


def test_a_few_decks_have_no_see_all_link(client, student, deck):
    assert "See all" not in home(client, student)
