"""The deck page's back link goes where the deck was opened from: the home page or Decks."""

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from flashcards.models import Deck, DeckEnrollment

pytestmark = pytest.mark.django_db
User = get_user_model()


@pytest.fixture
def deck(client):
    user = User.objects.create_user("kai", email="kai@example.com", password="pw")
    deck = Deck.objects.create(title="Hiragana", is_library=True)
    deck.cards.create(front="あ", back="a")
    DeckEnrollment.objects.create(student=user, deck=deck)
    client.force_login(user)
    return deck


def deck_page(client, deck, query="") -> str:
    return client.get(reverse("deck_detail", args=[deck.pk]) + query).content.decode()


def test_opened_from_home_it_goes_back_home(client, deck):
    assert '<a href="/">← Home</a>' in deck_page(client, deck, "?from=home")


def test_opened_from_anywhere_else_it_goes_back_to_decks(client, deck):
    assert f'<a href="{reverse("deck_list")}">← Decks</a>' in deck_page(client, deck)


def test_the_home_page_links_its_decks_with_from_home(client, deck):
    home = client.get("/").content.decode()
    assert f'{reverse("deck_detail", args=[deck.pk])}?from=home' in home


def learned(client, deck):
    from django.utils import timezone
    from flashcards.models import CardState
    user = User.objects.get(username="kai")
    CardState.objects.create(student=user, card=deck.cards.first(), fsrs_state=CardState.FSRSState.REVIEW,
                             due_at=timezone.now() + timezone.timedelta(days=3))


def test_extra_practice_keeps_the_way_back_home(client, deck):
    learned(client, deck)
    practice = f'{reverse("deck_practice", args=[deck.pk])}?from=home'
    assert practice in deck_page(client, deck, "?from=home")
    study = client.get(practice).content.decode()
    back = f'{reverse("deck_detail", args=[deck.pk])}?from=home'
    assert study.count(back) == 2  # "✕ End" and "Back to deck"


def test_extra_practice_from_decks_goes_back_to_the_plain_deck_page(client, deck):
    learned(client, deck)
    assert f'href="{reverse("deck_practice", args=[deck.pk])}"' in deck_page(client, deck)
    study = client.get(reverse("deck_practice", args=[deck.pk])).content.decode()
    assert "from=home" not in study
