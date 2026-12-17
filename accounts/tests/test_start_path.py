"""Start free, step 1: "Have you learned hiragana yet?" leads to a deck either way."""

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from accounts.deck_choice import SESSION_KEY
from accounts.start_path import kana_reader_order
from flashcards.models import Deck
from leads.models import FunnelCount

from .conftest import client_for

User = get_user_model()
pytestmark = pytest.mark.django_db
KANA_PICKER = reverse("deck_picker") + "?knows=kana"


@pytest.fixture
def katakana(db):
    deck = Deck.objects.create(title="Katakana", is_library=True)
    deck.cards.create(front="ア", back="a")
    return deck


def answer(client, value):
    return client.post(reverse("start"), {"start": value})


def count(event) -> int:
    row = FunnelCount.objects.filter(event=event).first()
    return row.count if row else 0


# ---------- the question ----------
def test_the_question_offers_two_answers(client):
    page = client.get(reverse("start")).content.decode()
    assert "Where are you starting?" in page and "I'm new to Japanese" in page and "I can read hiragana" in page
    assert "No account needed to try." in page
    assert 'name="start" value="new"' in page and 'name="start" value="kana"' in page
    assert "js/start_choice.js" in page


def test_logged_in_users_go_home(learner):
    assert client_for(learner).get(reverse("start")).url == reverse("home")


def test_entry_links_ask_the_question_first(client):
    header = client.get("/").content.decode()
    assert f'class="guest-start" href="{reverse("start")}"' in header


# ---------- brand new: straight into Hiragana ----------
def test_brand_new_goes_straight_to_the_hiragana_cards(client, hiragana, katakana):
    response = answer(client, "new")
    assert response.url == reverse("study_preview") and client.session[SESSION_KEY] == [hiragana.pk]
    assert not User.objects.exists()


def test_brand_new_is_counted_as_a_start_and_a_pick(client, hiragana):
    answer(client, "new")
    assert count(FunnelCount.Event.STARTED_NEW) == 1 and count(FunnelCount.Event.PICKED_DECKS) == 1


def test_the_cards_page_is_just_the_cards(client, hiragana):
    answer(client, "new")
    page = client.get(reverse("study_preview")).content.decode()
    assert 'id="card"' in page and "No account needed" not in page and "Great place to start" not in page


def test_an_unknown_answer_counts_as_brand_new(client, hiragana):
    assert answer(client, "").url == reverse("study_preview")


def test_with_no_default_deck_brand_new_sees_every_deck(client, katakana):
    response = answer(client, "new")
    assert response.url == reverse("deck_picker") and not client.session.get(SESSION_KEY)
    assert count(FunnelCount.Event.PICKED_DECKS) == 0


# ---------- reads some kana: the picker, with Katakana ticked ----------
def test_reading_kana_leads_to_the_picker(client, hiragana, katakana):
    response = answer(client, "kana")
    assert response.url == KANA_PICKER and SESSION_KEY not in client.session
    assert count(FunnelCount.Event.STARTED_KNOWING_KANA) == 1


def test_the_kana_picker_cheers_and_ticks_katakana(client, hiragana, katakana):
    page = client.get(KANA_PICKER).content.decode()
    assert "Nice, you're ahead already!" in page
    assert f'value="{katakana.pk}" checked' in page and f'value="{hiragana.pk}" checked' not in page


def test_the_kana_picker_falls_back_to_the_default_without_katakana(client, hiragana):
    page = client.get(KANA_PICKER).content.decode()
    assert f'value="{hiragana.pk}" checked' in page


def test_katakana_is_ticked_whatever_they_picked_before(client, hiragana, katakana):
    client.post(reverse("deck_picker"), {"decks": [hiragana.pk]})
    page = client.get(KANA_PICKER).content.decode()
    assert f'value="{katakana.pk}" checked' in page and f'value="{hiragana.pk}" checked' not in page


def test_the_kana_picker_puts_katakana_first_and_hiragana_last(client, hiragana, katakana):
    phrases = Deck.objects.create(title="Everyday Phrases", is_library=True)
    page = client.get(KANA_PICKER).content.decode()
    at = [page.index(f'value="{d.pk}"') for d in (katakana, phrases, hiragana)]
    assert at == sorted(at)


def test_the_kana_picker_drops_the_beginner_tag(client, hiragana, katakana):
    assert "New to Japanese?" not in client.get(KANA_PICKER).content.decode()
    assert "New to Japanese?" in client.get(reverse("deck_picker")).content.decode()


def test_the_picker_ignores_ticks_the_browser_kept(client, hiragana):
    page = client.get(KANA_PICKER).content.decode()
    assert 'autocomplete="off" data-fresh-on-return' in page and "js/fresh_on_return.js" in page


def test_the_plain_picker_has_no_cheer(client, hiragana, katakana):
    page = client.get(reverse("deck_picker")).content.decode()
    assert "What do you want to learn?" in page and "ahead already" not in page


# ---------- helpers ----------
def test_kana_reader_order_keeps_the_rest_in_place():
    decks = [Deck(title=t, is_default=t == "Hiragana") for t in ("Hiragana", "Everyday Phrases", "Katakana", "Numbers")]
    assert [d.title for d in kana_reader_order(decks)] == ["Katakana", "Everyday Phrases", "Numbers", "Hiragana"]
