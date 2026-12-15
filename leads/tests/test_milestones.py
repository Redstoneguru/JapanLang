from datetime import timedelta

import pytest
from django.utils import timezone

from flashcards.models import CardState, Deck
from leads import milestones
from leads.milestones import DEFAULT_DECK, KATAKANA, STREAK, new_milestone

from .conftest import review

pytestmark = pytest.mark.django_db
NOW = timezone.now()


def start_every_card(user, deck):
    for card in deck.cards.all():
        CardState.objects.create(student=user, card=card)


def test_nothing_reached_at_first(learner, hiragana):
    assert new_milestone(learner, NOW, []) == ""


def test_starting_every_default_deck_card(learner, hiragana):
    start_every_card(learner, hiragana)
    assert new_milestone(learner, NOW, []) == DEFAULT_DECK
    assert new_milestone(learner, NOW, [DEFAULT_DECK]) == ""


def test_inactive_cards_dont_need_starting(learner, hiragana):
    CardState.objects.create(student=learner, card=hiragana.cards.first())
    hiragana.cards.exclude(pk=hiragana.cards.first().pk).update(is_active=False)
    assert new_milestone(learner, NOW, []) == DEFAULT_DECK


def test_a_first_katakana_session(learner):
    katakana = Deck.objects.create(title="Katakana", is_library=True)
    review(learner, katakana.cards.create(front="ア", back="a"))
    assert new_milestone(learner, NOW, []) == KATAKANA


def test_a_seven_day_streak_comes_first(learner, hiragana):
    start_every_card(learner, hiragana)
    card = hiragana.cards.first()
    for days_ago in range(7):
        review(learner, card, NOW - timedelta(days=days_ago))
    assert new_milestone(learner, NOW, []) == STREAK
    assert new_milestone(learner, NOW, [STREAK]) == DEFAULT_DECK


def test_six_days_isnt_a_streak_yet(learner, hiragana):
    for days_ago in range(6):
        review(learner, hiragana.cards.first(), NOW - timedelta(days=days_ago))
    assert new_milestone(learner, NOW, []) == ""


def test_messages_name_the_starting_deck(hiragana):
    assert "Hiragana" in milestones.message(DEFAULT_DECK)
    assert "7 days" in milestones.message(STREAK) and "Katakana" in milestones.message(KATAKANA)
