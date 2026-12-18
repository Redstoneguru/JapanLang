"""The premade library decks (flashcards/seed/decks.json and `manage.py seed_decks`): the
data is well-formed, and re-seeding updates cards without losing anyone's history."""

import io
import json
from collections import Counter

import pytest
from django.core.management import call_command

from flashcards.management.commands.seed_decks import SEED_DIR, kana_decks, to_katakana
from flashcards.models import Card, Deck, DeckEnrollment, Review

from .helpers import learn, make_user

SPECS = kana_decks() + json.loads((SEED_DIR / "decks.json").read_text(encoding="utf-8"))
LIMIT = Card._meta.get_field("front").max_length


def seed():
    call_command("seed_decks", stdout=io.StringIO())


@pytest.mark.parametrize("spec", SPECS, ids=[s["title"] for s in SPECS])
def test_every_deck_is_well_formed(spec):
    assert spec["title"] and spec["category"] and spec["description"] and spec["cards"]
    for card in spec["cards"]:
        front, reading, back = card
        assert front.strip() and back.strip() and front == front.strip(), card
        assert max(len(front), len(reading), len(back)) <= LIMIT


@pytest.mark.parametrize("spec", SPECS, ids=[s["title"] for s in SPECS])
def test_no_deck_repeats_a_front(spec):
    """Re-seeding matches cards by their front, so a repeat would overwrite the other card."""
    repeats = [front for front, n in Counter(c[0] for c in spec["cards"]).items() if n > 1]
    assert repeats == []


def test_deck_titles_are_unique():
    assert len({s["title"] for s in SPECS}) == len(SPECS)


def test_to_katakana():
    assert to_katakana("あいう ん ゔ abc") == "アイウ ン ヴ abc"


@pytest.mark.django_db
def test_seeding_twice_changes_nothing():
    seed()
    before = list(Card.objects.order_by("id").values_list("id", "front", "back", "position"))
    seed()
    assert list(Card.objects.order_by("id").values_list("id", "front", "back", "position")) == before
    assert Deck.objects.filter(is_library=True).count() == len(SPECS)


@pytest.mark.django_db
def test_reseeding_restores_a_removed_card_and_its_text_keeping_history():
    seed()
    student = make_user("mia")
    card = Deck.objects.get(title="Hiragana").cards.get(front="あ")
    learn(student, card)
    Card.objects.filter(pk=card.pk).update(is_active=False, back="changed", position=99)
    seed()
    card.refresh_from_db()
    assert (card.is_active, card.back, card.position) == (True, "a", 0)
    assert Review.objects.filter(card=card).count() == 2


@pytest.mark.django_db
def test_reseeding_keeps_the_tutors_default_choice():
    seed()
    Deck.objects.filter(title="Hiragana").update(is_default=False)
    Deck.objects.filter(title="Katakana").update(is_default=True)
    seed()
    assert list(Deck.objects.filter(is_default=True).values_list("title", flat=True)) == ["Katakana"]


@pytest.mark.django_db
def test_seeding_gives_existing_accounts_the_default_deck_once():
    student = make_user("mia")
    seed()
    seed()
    assert list(DeckEnrollment.objects.filter(student=student).values_list("deck__title", flat=True)) == ["Hiragana"]


@pytest.mark.django_db
def test_seeding_leaves_people_who_removed_the_default_deck_alone():
    seed()
    student = make_user("mia")
    DeckEnrollment.objects.filter(student=student).update(active=False)
    seed()
    assert not DeckEnrollment.objects.filter(student=student, active=True).exists()
