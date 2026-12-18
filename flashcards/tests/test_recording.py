"""Recording an answer (services.record_review / record_practice): the card's FSRS state
moves on, and every rep is logged with the scheduler's numbers before and after."""

from datetime import timedelta

import pytest
from django.utils import timezone

from flashcards import services, srs
from flashcards.models import Review, StudySession

from .helpers import (EASY, FORGOT, GOT_IT, HARD, LEARNED, LEARNING, RELEARNING, TOKYO, clock, learn, local,
                      make_deck, make_user, new_session, state_of)

pytestmark = pytest.mark.django_db


@pytest.fixture
def mia():
    return make_user("mia")


@pytest.fixture
def card(mia):
    return make_deck("A", 3, enroll=mia).cards.order_by("position").first()


def test_first_answer_makes_the_state_and_is_marked_new(mia, card):
    review = services.record_review(mia, card, GOT_IT)
    state = state_of(mia, card)
    assert review.was_new and (state.total_reviews, state.reps, state.lapses) == (1, 1, 0)
    assert not services.record_review(mia, card, GOT_IT).was_new


def test_the_log_carries_the_scheduler_numbers(mia, card):
    first = services.record_review(mia, card, GOT_IT, response_ms=1500)
    second = services.record_review(mia, card, GOT_IT)
    state = state_of(mia, card)
    assert (first.stability_before, first.interval_before, first.response_ms) == (None, 0, 1500)
    assert second.stability_before == first.stability_after and second.difficulty_before == first.difficulty_after
    assert (second.stability_after, second.interval_after) == (state.stability, state.interval_days)
    assert first.deck_id == card.deck_id and first.is_practice is False


def test_interval_days_is_the_gap_to_the_due_date(mia, card):
    services.record_review(mia, card, GOT_IT)
    state = state_of(mia, card)
    gap = (state.due_at - state.last_reviewed_at).total_seconds() / 86400
    assert state.interval_days == pytest.approx(gap, abs=1e-4)


def test_forgot_on_a_learned_card_is_a_lapse_and_resets_the_run(mia, card):
    learn(mia, card, timezone.now() - timedelta(days=10))
    with clock(state_of(mia, card).due_at):
        services.record_review(mia, card, FORGOT)
    state = state_of(mia, card)
    assert (state.fsrs_state, state.lapses, state.reps, state.total_reviews) == (RELEARNING, 1, 0, 3)


def test_forgot_while_learning_isnt_a_lapse(mia, card):
    services.record_review(mia, card, FORGOT)
    services.record_review(mia, card, FORGOT)
    state = state_of(mia, card)
    assert (state.fsrs_state, state.lapses, state.reps) == (LEARNING, 0, 0)


@pytest.mark.parametrize("rating", [HARD, EASY])
def test_the_api_ratings_the_page_doesnt_show_still_work(mia, card, rating):
    review = services.record_review(mia, card, rating)
    assert review.rating == rating and review.correct and state_of(mia, card).reps == 1


def test_easy_on_a_new_card_learns_it_at_once_due_next_study_day(mia, card):
    mia.time_zone = "Asia/Tokyo"
    mia.save()
    when = local("2027-01-05 21:00", TOKYO)
    with clock(when):
        services.record_review(mia, card, EASY)
    state = state_of(mia, card)
    assert state.fsrs_state == LEARNED and state.due_at == local("2027-01-06 04:00", TOKYO)


def test_the_next_day_rule_uses_the_students_own_zone(settings, mia, card):
    settings.TIME_ZONE = "America/Los_Angeles"
    mia.time_zone = "Asia/Tokyo"
    mia.save()
    learn(mia, card, local("2027-01-05 23:00", TOKYO))
    assert state_of(mia, card).due_at == local("2027-01-06 04:00", TOKYO)


def test_an_unknown_zone_falls_back_to_the_servers(settings, mia, card):
    settings.TIME_ZONE = "Asia/Tokyo"
    mia.time_zone = "Mars/Olympus_Mons"
    mia.save()
    learn(mia, card, local("2027-01-05 23:00", TOKYO))
    assert state_of(mia, card).due_at == local("2027-01-06 04:00", TOKYO)


def test_retrievability_is_logged_from_the_second_review(mia, card):
    learn(mia, card, timezone.now() - timedelta(days=5))
    review = services.record_review(mia, card, GOT_IT)
    assert 0 < review.retrievability < 1


def test_reading_shown_is_logged_but_changes_nothing(mia):
    deck = make_deck("B", 2)
    hinted, plain = deck.cards.all()
    services.record_review(mia, hinted, GOT_IT, reading_shown=True)
    services.record_review(mia, plain, GOT_IT)
    assert Review.objects.get(card=hinted).reading_shown and not Review.objects.get(card=plain).reading_shown
    assert state_of(mia, hinted).stability == state_of(mia, plain).stability


def test_reviews_belong_to_their_session(mia, card):
    session = new_session(mia)
    assert services.record_review(mia, card, GOT_IT, session=session).session == session


def test_two_students_have_separate_states(mia, card):
    ben = make_user("ben")
    services.record_review(mia, card, FORGOT)
    learn(ben, card)
    assert state_of(mia, card).fsrs_state == LEARNING and state_of(ben, card).fsrs_state == LEARNED


# ---------- extra practice ----------
def test_practice_logs_the_answer_without_moving_the_schedule(mia, card):
    learn(mia, card, timezone.now() - timedelta(days=2))
    before = state_of(mia, card)
    session = StudySession.objects.create(student=mia, mode=StudySession.Mode.PRACTICE, deck=card.deck)
    review = services.record_practice(mia, card, FORGOT, response_ms=900, session=session, reading_shown=True)
    after = state_of(mia, card)
    assert (after.due_at, after.stability, after.total_reviews, after.lapses) == \
        (before.due_at, before.stability, before.total_reviews, before.lapses)
    assert review.is_practice and review.reading_shown and review.response_ms == 900
    assert review.stability_before == review.stability_after == before.stability
    assert review.interval_before == review.interval_after == before.interval_days
    assert 0 < review.retrievability < 1


def test_practice_on_a_card_never_studied_is_logged_with_no_numbers(mia, card):
    review = services.record_practice(mia, card, GOT_IT)
    assert review.is_practice and review.stability_before is None and review.retrievability is None
    assert not review.was_new and not services.new_card_ids_today(mia)


def test_review_rows_round_retrievability_to_four_places(mia, card):
    learn(mia, card, timezone.now() - timedelta(days=4))
    review = services.record_practice(mia, card, GOT_IT)
    assert review.retrievability == round(review.retrievability, 4)
    assert srs.retrievability_now(state_of(mia, card), review.reviewed_at) == pytest.approx(review.retrievability, abs=1e-4)
