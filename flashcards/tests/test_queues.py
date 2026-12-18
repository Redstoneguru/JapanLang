"""Which cards each study mode offers (flashcards/services.py), and the counts on the home
page and deck pages that promise them."""

from datetime import timedelta

import pytest
from django.utils import timezone

from flashcards import services
from flashcards.models import CardState, DeckEnrollment, StudySession

from .helpers import FORGOT, GOT_IT, RELEARNING, clock, learn, make_deck, make_user, new_session

pytestmark = pytest.mark.django_db
NEW, REVIEW, PRACTICE = StudySession.Mode.NEW, StudySession.Mode.REVIEW, StudySession.Mode.PRACTICE


@pytest.fixture
def mia():
    return make_user("mia")


def ids(cards) -> set:
    return {c.id for c in cards}


def queue(student, mode, deck=None) -> list:
    return services.build_queue(student, mode, deck)[1]


def make_due(student, cards):
    CardState.objects.filter(student=student, card__in=cards).update(due_at=timezone.now() - timedelta(hours=1))


# ---------- picking new cards ----------
def test_pick_nothing_for_a_zero_or_negative_limit(mia):
    make_deck(enroll=mia)
    assert services.pick_new_cards(mia, 0) == [] and services.pick_new_cards(mia, -3) == []


def test_pick_takes_turns_between_decks_in_the_order_they_were_added(mia):
    first, second = make_deck("A", 2, enroll=mia), make_deck("B", 6, enroll=mia)
    picked = services.pick_new_cards(mia, 6)
    assert sorted(c.front for c in picked) == ["A 0", "A 1", "B 0", "B 1", "B 2", "B 3"]
    assert first.enrollments.get().added_at <= second.enrollments.get().added_at


def test_pick_stops_when_every_deck_runs_out(mia):
    make_deck("A", 2, enroll=mia)
    make_deck("B", 1, enroll=mia)
    assert len(services.pick_new_cards(mia, 50)) == 3


def test_pick_follows_each_decks_own_order(mia):
    deck = make_deck("A", 0, enroll=mia)
    for front, position in (("third", 9), ("first", 1), ("second", 5)):
        deck.cards.create(front=front, back="x", position=position)
    assert {c.front for c in services.pick_new_cards(mia, 2)} == {"first", "second"}


def test_pick_skips_removed_cards_seen_cards_and_removed_decks(mia):
    deck = make_deck("A", 4, enroll=mia)
    gone = make_deck("Gone", 3, enroll=mia)
    DeckEnrollment.objects.filter(deck=gone).update(active=False)
    cards = list(deck.cards.order_by("position"))
    cards[0].is_active = False
    cards[0].save()
    learn(mia, cards[1])
    assert ids(services.pick_new_cards(mia, 10)) == ids(cards[2:])


def test_pick_ignores_decks_never_added(mia):
    make_deck("Not mine", 5)
    assert services.pick_new_cards(mia, 10) == []


# ---------- build_queue ----------
def test_unknown_mode_is_refused(mia):
    with pytest.raises(services.StudyModeUnavailable, match="Unknown study mode"):
        services.build_queue(mia, "cram")
    assert not StudySession.objects.exists()


def test_new_and_review_mix_all_decks_even_if_a_deck_is_given(mia):
    deck, other = make_deck("A", 2, enroll=mia), make_deck("B", 2, enroll=mia)
    session, cards = services.build_queue(mia, NEW, deck)
    assert session.deck is None and session.mode == NEW and ids(cards) == ids(deck.cards.all()) | ids(other.cards.all())


def test_new_cards_are_marked_new_and_review_cards_are_not(mia):
    deck = make_deck("A", 3, enroll=mia)
    learn(mia, deck.cards.first())
    make_due(mia, deck.cards.all())
    assert all(c.is_new for c in queue(mia, NEW))
    assert [c.is_new for c in queue(mia, REVIEW)] == [False]


def test_review_offers_due_learned_cards_only(mia):
    deck = make_deck("A", 4, enroll=mia)
    due, later, relearning, started = deck.cards.order_by("position")
    for card in (due, later, relearning):
        learn(mia, card)
    make_due(mia, [due, relearning])
    CardState.objects.filter(card=relearning).update(fsrs_state=RELEARNING)
    services.record_review(mia, started, GOT_IT, session=new_session(mia))  # unfinished new card
    assert ids(queue(mia, REVIEW)) == {due.id, relearning.id}


def test_review_skips_removed_cards_and_removed_decks(mia):
    deck, other = make_deck("A", 2, enroll=mia), make_deck("B", 1, enroll=mia)
    for card in list(deck.cards.all()) + list(other.cards.all()):
        learn(mia, card)
    make_due(mia, deck.cards.all() | other.cards.all())
    deck.cards.filter(position=0).update(is_active=False)
    DeckEnrollment.objects.filter(deck=other).update(active=False)
    assert ids(queue(mia, REVIEW)) == {deck.cards.get(position=1).id}


def test_each_session_is_saved_for_the_student(mia):
    make_deck("A", 1, enroll=mia)
    session, _ = services.build_queue(mia, REVIEW)
    assert session.student == mia and session.ended_at is None and session.from_free_trial is False


# ---------- extra practice ----------
def test_practice_needs_a_deck_in_my_decks(mia):
    deck = make_deck("A", 2)
    with pytest.raises(services.StudyModeUnavailable, match="Choose a deck"):
        services.build_queue(mia, PRACTICE)
    with pytest.raises(services.StudyModeUnavailable, match="Add this deck"):
        services.build_queue(mia, PRACTICE, deck)


def test_practice_waits_for_due_reviews_in_any_of_my_decks(mia):
    deck, other = make_deck("A", 1, enroll=mia), make_deck("B", 1, enroll=mia)
    learn(mia, deck.cards.get())
    learn(mia, other.cards.get())
    make_due(mia, other.cards.all())
    with pytest.raises(services.StudyModeUnavailable, match="due reviews"):
        services.build_queue(mia, PRACTICE, deck)


def test_practice_ignores_due_cards_in_decks_removed_from_my_decks(mia):
    deck, other = make_deck("A", 1, enroll=mia), make_deck("B", 1, enroll=mia)
    learn(mia, deck.cards.get())
    learn(mia, other.cards.get())
    make_due(mia, other.cards.all())
    DeckEnrollment.objects.filter(deck=other).update(active=False)
    assert ids(queue(mia, PRACTICE, deck)) == {deck.cards.get().id}


def test_practice_offers_only_this_decks_learned_cards(mia):
    deck, other = make_deck("A", 3, enroll=mia), make_deck("B", 1, enroll=mia)
    learned, started, _ = deck.cards.order_by("position")
    learn(mia, learned)
    learn(mia, other.cards.get())
    services.record_review(mia, started, GOT_IT, session=new_session(mia))
    assert ids(queue(mia, PRACTICE, deck)) == {learned.id}
    assert not any(c.is_new for c in queue(mia, PRACTICE, deck))


def test_practice_session_remembers_its_deck(mia):
    deck = make_deck("A", 1, enroll=mia)
    session, _ = services.build_queue(mia, PRACTICE, deck)
    assert session.deck == deck


# ---------- the New pile and the daily limit ----------
def test_new_pile_sorts_unfinished_cards_into_today_and_earlier(mia):
    deck = make_deck("A", 3, enroll=mia)
    old, today, _ = deck.cards.order_by("position")
    yesterday = timezone.now() - timedelta(days=1)
    with clock(yesterday):
        services.record_review(mia, old, GOT_IT, session=new_session(mia))
    services.record_review(mia, today, GOT_IT, session=new_session(mia))
    pile = services.new_pile(mia)
    assert pile["continuing"] == [today] and pile["leftover"] == [old] and pile["allowance"] == 9


def test_unfinished_cards_come_oldest_first(mia):
    deck = make_deck("A", 3, enroll=mia)
    cards = list(deck.cards.order_by("position"))
    for days_ago, card in zip((1, 3, 2), cards):
        with clock(timezone.now() - timedelta(days=days_ago)):
            services.record_review(mia, card, FORGOT, session=new_session(mia))
    assert services.unfinished_new_cards(mia) == [cards[1], cards[2], cards[0]]


def test_continuing_cards_are_offered_even_past_the_limit(mia):
    mia.new_cards_per_day = 1
    mia.save()
    deck = make_deck("A", 3, enroll=mia)
    session = new_session(mia)
    for card in deck.cards.all()[:2]:
        services.record_review(mia, card, GOT_IT, session=session)  # then the limit was lowered
    assert len(queue(mia, NEW)) == 2 and services.study_summary(mia)["new"] == 2


def test_practice_and_reviews_dont_use_up_new_cards(mia):
    deck = make_deck("A", 12, enroll=mia)
    card = deck.cards.first()
    learn(mia, card, timezone.now() - timedelta(days=3))
    make_due(mia, [card])
    review = StudySession.objects.create(student=mia, mode=REVIEW)
    services.record_review(mia, card, GOT_IT, session=review)
    practice = StudySession.objects.create(student=mia, mode=PRACTICE, deck=deck)
    services.record_practice(mia, card, GOT_IT, session=practice)
    assert services.new_allowance_today(mia) == 10


def test_a_paused_limit_offers_no_fresh_cards(mia):
    mia.new_cards_per_day = 0
    mia.save()
    make_deck("A", 5, enroll=mia)
    summary = services.study_summary(mia)
    assert queue(mia, NEW) == [] and summary["new"] == 0 and summary["limit_reached"] is True


def test_limit_reached_only_when_cards_are_waiting(mia):
    mia.new_cards_per_day = 2
    mia.save()
    deck = make_deck("A", 2, enroll=mia)
    for card in deck.cards.all():
        learn(mia, card)
    assert services.study_summary(mia)["limit_reached"] is False  # nothing left to learn anyway


# ---------- the summary matches what the sessions offer ----------
@pytest.mark.parametrize("limit, deck_sizes, learned", [(10, [5], 0), (3, [5, 5], 0), (5, [2], 2), (0, [4], 1), (7, [], 0)])
def test_summary_counts_match_the_queues(mia, limit, deck_sizes, learned):
    mia.new_cards_per_day = limit
    mia.save()
    decks = [make_deck(f"D{n}", size, enroll=mia) for n, size in enumerate(deck_sizes)]
    for card in [c for d in decks for c in d.cards.all()][:learned]:
        learn(mia, card, timezone.now() - timedelta(days=30))
    summary = services.study_summary(mia)
    assert summary["new"] == len(queue(mia, NEW)) and summary["due"] == len(queue(mia, REVIEW))
    assert summary["deck_count"] == len(deck_sizes)


def test_summary_reports_unseen_and_unfinished(mia):
    deck = make_deck("A", 5, enroll=mia)
    services.record_review(mia, deck.cards.first(), FORGOT, session=new_session(mia))
    summary = services.study_summary(mia)
    assert (summary["unseen"], summary["unfinished"], summary["new_learned_today"]) == (4, 1, 1)


# ---------- deck progress ----------
def test_deck_progress_counts(mia):
    deck = make_deck("A", 5, enroll=mia)
    a, b, c, d, _ = deck.cards.order_by("position")
    learn(mia, a)
    learn(mia, b)
    make_due(mia, [b])
    services.record_review(mia, c, GOT_IT, session=new_session(mia))
    d.is_active = False
    d.save()
    assert services.deck_progress(deck, mia) == {"total": 4, "seen": 3, "unseen": 1, "due": 1, "learned": 2}


def test_deck_progress_is_per_student(mia):
    deck = make_deck("A", 3, enroll=mia)
    learn(make_user("ben"), deck.cards.first())
    assert services.deck_progress(deck, mia)["seen"] == 0


def test_enrolled_decks_and_is_enrolled(mia):
    deck, other = make_deck("A", 1, enroll=mia), make_deck("B", 1)
    assert list(services.enrolled_decks(mia)) == [deck]
    assert services.is_enrolled(mia, deck) and not services.is_enrolled(mia, other)
