"""After picking decks: the study page with their first card, behind a sign-up pop-up."""

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from accounts.deck_choice import SESSION_KEY
from flashcards.models import Deck, DeckEnrollment

from .conftest import client_for

User = get_user_model()
pytestmark = pytest.mark.django_db
SIGNUP = {"first_name": "Mia", "email": "mia@example.com", "password": "Kana-2027!", "website": ""}


@pytest.fixture
def katakana(db):
    deck = Deck.objects.create(title="Katakana", is_library=True)
    deck.cards.create(front="イ", back="i", position=1)
    deck.cards.create(front="ア", back="a", position=0)
    return deck


def pick(client, *decks):
    return client.post(reverse("deck_picker"), {"decks": [d.pk for d in decks]})


def preview(client) -> str:
    return client.get(reverse("study_preview")).content.decode()


def test_picking_decks_goes_to_the_study_preview(client, katakana):
    assert pick(client, katakana).url == reverse("study_preview")


def test_preview_shows_the_first_card_locked_behind_the_sign_up_popup(client, katakana):
    pick(client, katakana)
    page = preview(client)
    assert '<div class="front jp">ア</div>' in page and "inert" in page and "2 left" in page
    assert "data-signup-dialog open" in page and "First, create your free account" in page
    assert 'name="password"' in page and "signup_modal.js" in page and "Katakana" in page


def test_first_card_comes_from_the_first_picked_deck(client, hiragana, katakana):
    pick(client, hiragana, katakana)
    assert '<div class="front jp">あ</div>' in preview(client)


def test_new_count_is_capped_at_the_daily_limit(client, katakana, settings):
    settings.FLASHCARDS_NEW_PER_DAY = 1
    pick(client, katakana)
    assert "Your first 1 cards are ready" in preview(client)


def test_without_picks_the_preview_sends_them_to_the_picker(client):
    assert client.get(reverse("study_preview")).url == reverse("deck_picker")


def test_logged_in_users_go_home(learner):
    assert client_for(learner).get(reverse("study_preview")).url == reverse("home")


def test_signing_up_in_the_popup_starts_the_real_session_with_the_picks(client, hiragana, katakana, mailoutbox):
    pick(client, katakana)
    response = client.post(reverse("study_preview"), SIGNUP)
    user = User.objects.get(email="mia@example.com")
    assert response.url == "/study/?mode=new" and SESSION_KEY not in client.session
    assert set(DeckEnrollment.objects.filter(student=user, active=True).values_list("deck__title", flat=True)) == {"Katakana"}


def test_mistakes_show_the_preview_again_with_the_popup_and_errors(client, katakana, mailoutbox):
    pick(client, katakana)
    response = client.post(reverse("study_preview"), {**SIGNUP, "password": "123"})
    page = response.content.decode()
    assert response.status_code == 200 and "data-signup-dialog open" in page and "errorlist" in page
    assert not User.objects.exists()


def test_a_taken_email_offers_log_in_in_the_popup(client, learner, katakana):
    pick(client, katakana)
    page = client.post(reverse("study_preview"), SIGNUP).content.decode()
    assert "Log in instead" in page and "Your picked decks will be added" in page
