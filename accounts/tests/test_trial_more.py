"""The free trial's "Later": up to MAX_SETS sets of free cards before an account. The page
hands out every set; the tab studies the sets it has opened (static/js/trial_source.js)."""

import json

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from accounts.trial_cards import MAX_SETS, TRIAL_SIZE
from flashcards.models import Deck, Review
from leads.models import FunnelCount

User = get_user_model()
pytestmark = pytest.mark.django_db
SIGNUP = {"first_name": "Mia", "email": "mia@example.com", "password": "Kana-2027!", "website": ""}
GOT_IT = 3


def deck_of(size: int, title="Hiragana") -> Deck:
    deck = Deck.objects.create(title=title, is_library=True, is_default=True)
    for n in range(size):
        deck.cards.create(front=f"k{n}", back=str(n), position=n)
    return deck


@pytest.fixture
def big_deck(db):
    return deck_of(TRIAL_SIZE * MAX_SETS + 2)


def start(client, deck):
    client.post(reverse("deck_picker"), {"decks": [deck.pk]})
    return client.get(reverse("study_preview"))


def later(client):
    return client.post(reverse("trial_more"))


def count(event) -> int:
    row = FunnelCount.objects.filter(event=event).first()
    return row.count if row else 0


def learned(cards) -> str:
    return json.dumps([{"card": c["id"], "rating": GOT_IT, "response_ms": 900} for c in cards for _ in range(2)])


# ---------- what the page hands out ----------
def test_the_page_hands_out_every_set_and_offers_more(client, big_deck):
    page = start(client, big_deck)
    assert len(page.context["trial_cards"]) == TRIAL_SIZE * MAX_SETS and page.context["more_cards"]
    html = page.content.decode()
    assert f"Later: {TRIAL_SIZE} more cards first" in html and "data-trial-not-now hidden" in html
    assert f"window.TRIAL = {{ size: {TRIAL_SIZE}, maxSets: {MAX_SETS} }}" in html


def test_a_small_deck_offers_no_more(client):
    page = start(client, deck_of(TRIAL_SIZE))
    assert not page.context["more_cards"] and "Not now" in page.content.decode()
    assert "data-trial-later" not in page.content.decode()


def test_nothing_kept_on_the_server_changes_what_a_new_trial_gets(client, big_deck):
    start(client, big_deck)
    for _ in range(MAX_SETS):
        later(client)
    assert len(client.get(reverse("study_preview")).context["trial_cards"]) == TRIAL_SIZE * MAX_SETS


# ---------- Later ----------
def test_later_counts_the_tap_and_goes_back_to_the_cards(client, big_deck):
    start(client, big_deck)
    response = later(client)
    assert response.url == reverse("study_preview") and count(FunnelCount.Event.TRIAL_MORE_CARDS) == 1


def test_later_needs_a_post(client, big_deck):
    start(client, big_deck)
    assert client.get(reverse("trial_more")).status_code == 405


# ---------- signing up after more sets ----------
def test_answers_from_every_set_are_saved(client, big_deck, mailoutbox):
    cards = start(client, big_deck).context["trial_cards"][:2 * TRIAL_SIZE]
    client.post(reverse("study_preview"), {**SIGNUP, "trial_answers": learned(cards)})
    user = User.objects.get(email="mia@example.com")
    assert Review.objects.filter(student=user).values("card").distinct().count() == 2 * TRIAL_SIZE
    assert count(FunnelCount.Event.SIGNED_UP_AFTER_MORE_CARDS) == 1


def test_signing_up_after_the_first_set_is_not_counted_as_more(client, big_deck, mailoutbox):
    cards = start(client, big_deck).context["trial_cards"][:TRIAL_SIZE]
    client.post(reverse("study_preview"), {**SIGNUP, "trial_answers": learned(cards)})
    assert count(FunnelCount.Event.SIGNED_UP_AFTER_MORE_CARDS) == 0


# ---------- the pop-up ----------
def test_the_popup_gives_the_reason_and_the_words(client, big_deck):
    page = start(client, big_deck).content.decode()
    assert "aren't saved yet" in page and "Close this tab and they're gone." in page and "come back tomorrow" in page
    assert page.count("data-trial-cards") == 4  # pop-up title and button, end-screen heading and button
    assert 'id="first-words"' in page and "data-first-word" in page and "js/first_word.js" in page


def test_a_full_free_trial_leaves_sign_up_day_its_new_cards(client, mailoutbox):
    """All 20 free cards studied before sign-up don't use up the first day's daily limit."""
    deck = deck_of(TRIAL_SIZE * MAX_SETS + 15)
    cards = start(client, deck).context["trial_cards"]
    home = client.post(reverse("study_preview"), {**SIGNUP, "trial_answers": learned(cards)}, follow=True)
    page = " ".join(home.content.decode().split())
    limit = User.objects.get(email="mia@example.com").new_cards_per_day
    assert f"Learn {limit} new cards" in page and f"0 of {limit} new cards started today" in page
