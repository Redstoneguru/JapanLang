"""Free cards studied before sign-up don't use up sign-up day's new-card limit
(StudySession.from_free_trial, flashcards/services.new_card_ids_today), so a learner who
studied the whole free trial still has new cards to learn on their first day."""

import pytest
from django.contrib.auth import get_user_model

from flashcards import services
from flashcards.home_hero import NEW_ONLY, HomeHero
from flashcards.models import Deck, DeckEnrollment, Review, StudySession

pytestmark = pytest.mark.django_db
User = get_user_model()
GOT_IT, FORGOT = 3, 1


@pytest.fixture
def mia():
    user = User.objects.create_user("mia", email="mia@example.com", password="pw", role=User.Role.LEARNER)
    user.new_cards_per_day = 10
    user.save()
    return user


@pytest.fixture
def deck(mia):
    deck = Deck.objects.create(title="Hiragana", is_library=True)
    for n in range(40):
        deck.cards.create(front=f"card {n}", back="b", position=n)
    DeckEnrollment.objects.create(student=mia, deck=deck)
    return deck


def cards(deck, start: int, count: int) -> list:
    return list(deck.cards.order_by("position")[start:start + count])


def study(student, card_list, free_trial=False, ratings=(GOT_IT, GOT_IT)) -> None:
    session = StudySession.objects.create(student=student, mode=StudySession.Mode.NEW, from_free_trial=free_trial)
    for card in card_list:
        for rating in ratings:
            services.record_review(student, card, rating, session=session)


def test_free_trial_cards_leave_the_full_limit(mia, deck):
    study(mia, cards(deck, 0, 20), free_trial=True)
    assert services.new_learned_today(mia) == 0
    assert services.new_allowance_today(mia) == 10


def test_home_offers_new_cards_after_a_full_free_trial(mia, deck):
    study(mia, cards(deck, 0, 20), free_trial=True)
    summary = services.study_summary(mia)
    assert summary["new"] == 10 and not summary["limit_reached"]
    assert HomeHero(mia, summary).layout == NEW_ONLY


def test_new_queue_skips_the_free_trial_cards(mia, deck):
    trial = cards(deck, 0, 20)
    study(mia, trial, free_trial=True)
    _, queue = services.build_queue(mia, StudySession.Mode.NEW)
    assert len(queue) == 10 and not set(queue) & set(trial)


def test_cards_studied_after_sign_up_still_count(mia, deck):
    study(mia, cards(deck, 0, 20), free_trial=True)
    study(mia, cards(deck, 20, 4))
    assert services.new_learned_today(mia) == 4
    assert services.new_allowance_today(mia) == 6


def test_finishing_a_free_trial_card_after_sign_up_counts_once(mia, deck):
    unfinished = cards(deck, 0, 1)
    study(mia, unfinished, free_trial=True, ratings=(FORGOT,))
    assert services.new_allowance_today(mia) == 10
    study(mia, unfinished)
    assert services.new_learned_today(mia) == 1


def test_reviews_without_a_session_still_count(mia, deck):
    for card in cards(deck, 0, 3):
        services.record_review(mia, card, GOT_IT)
    assert Review.objects.filter(student=mia, session__isnull=True).count() == 3
    assert services.new_learned_today(mia) == 3
