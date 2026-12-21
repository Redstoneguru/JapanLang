"""Study logic: building a study queue and recording a review."""

import random

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from . import srs
from .learning_progress import mark_progress
from .next_reviews import NextReviews
from .models import Card, CardState, Deck, DeckEnrollment, Review, StudySession


def start_of_today(student):
    """When the student's study day began (4am on their own clock), so the daily
    new-card limit and the next-day rule for new cards use the same day."""
    return srs.study_day_start(timezone.now(), student.study_zone)


def enrolled_decks(student):
    """The student's 'My decks'."""
    return Deck.objects.filter(enrollments__student=student, enrollments__active=True)


def is_enrolled(student, deck) -> bool:
    return DeckEnrollment.objects.filter(student=student, deck=deck, active=True).exists()


def _active_cards(student):
    return Card.objects.filter(is_active=True, deck__in=enrolled_decks(student))


def new_card_ids_today(student) -> set[int]:
    """Cards worked on as new cards today: first shown today, or a leftover unfinished
    card continued in a New session today. Each counts once towards the daily limit.
    Free cards studied before sign-up don't count, so sign-up day still has its full limit."""
    today = Review.objects.filter(student=student, is_practice=False, reviewed_at__gte=start_of_today(student))
    today = today.exclude(session__from_free_trial=True)
    as_new = today.filter(Q(was_new=True) | Q(session__mode=StudySession.Mode.NEW))
    return set(as_new.values_list("card_id", flat=True))


def new_learned_today(student) -> int:
    return len(new_card_ids_today(student))


def new_allowance_today(student) -> int:
    """How many more new cards (fresh or leftover) the student may take on today."""
    return max(0, student.new_cards_per_day - new_learned_today(student))


LEARNING = CardState.FSRSState.LEARNING


def _due_states(student, now=None):
    """Learned cards that are due. Unfinished new cards are never due: they stay in the New pile."""
    return CardState.objects.filter(
        student=student, due_at__lte=now or timezone.now(), card__in=_active_cards(student)
    ).exclude(fsrs_state=LEARNING)


def unfinished_new_cards(student) -> list:
    """New cards started but not yet learned (two "Got it"s in a row), oldest first.
    They stay in the New pile, with their progress, until they're learned there."""
    cards = _active_cards(student).filter(states__student=student, states__fsrs_state=LEARNING)
    return list(cards.order_by("states__last_reviewed_at", "id"))


def new_pile(student) -> dict:
    """What the New button offers today.

    continuing  unfinished cards already counted today: always offered
    leftover    unfinished cards from earlier days: take today's places first
    allowance   places left today for leftover and fresh cards
    """
    today = new_card_ids_today(student)
    unfinished = unfinished_new_cards(student)
    return {
        "continuing": [c for c in unfinished if c.id in today],
        "leftover": [c for c in unfinished if c.id not in today],
        "allowance": new_allowance_today(student),
    }


def study_summary(student) -> dict:
    """Counts for the home screen's Review and New buttons."""
    unseen = _active_cards(student).exclude(states__student=student).count()
    pile = new_pile(student)
    waiting = len(pile["leftover"]) + unseen  # cards that need one of today's places
    started = new_learned_today(student)
    return {
        "due": _due_states(student).count(),
        "new": len(pile["continuing"]) + min(waiting, pile["allowance"]),
        "unfinished": len(pile["continuing"]) + len(pile["leftover"]),
        "unseen": unseen,
        "new_learned_today": started,
        "daily_limit": student.new_cards_per_day,
        "limit_reached": pile["allowance"] == 0 and waiting > 0,
        "past_limit": started > student.new_cards_per_day,  # e.g. the limit was lowered today
        "deck_count": enrolled_decks(student).count(),
        "review_hint": NextReviews(student).hint(),
    }


def deck_progress(deck: Deck, student) -> dict:
    """Per-deck counts for deck tiles and the deck page."""
    now = timezone.now()
    active = deck.cards.filter(is_active=True)
    total = active.count()
    states = CardState.objects.filter(student=student, card__in=active)
    seen = states.count()
    return {
        "total": total,
        "seen": seen,
        "unseen": total - seen,
        "due": states.filter(due_at__lte=now).exclude(fsrs_state=LEARNING).count(),
        "learned": states.filter(fsrs_state=CardState.FSRSState.REVIEW).count(),
    }


def pick_new_cards(student, limit: int) -> list:
    """Take new cards evenly from each of the student's decks (round-robin),
    in each deck's own order, then shuffle them together."""
    if limit <= 0:
        return []
    seen_ids = CardState.objects.filter(student=student).values_list("card_id", flat=True)
    pools = []
    for enrollment in DeckEnrollment.objects.filter(student=student, active=True).order_by("added_at", "id"):
        cards = list(
            enrollment.deck.cards.filter(is_active=True).exclude(id__in=seen_ids).order_by("position", "id")[:limit]
        )
        if cards:
            pools.append(cards)
    picked = []
    while len(picked) < limit and pools:
        for pool in list(pools):
            if len(picked) >= limit:
                break
            picked.append(pool.pop(0))
            if not pool:
                pools.remove(pool)
    random.shuffle(picked)
    return picked


class StudyModeUnavailable(Exception):
    pass


def _new_queue(student, deck, now) -> list:
    """Today's new cards: unfinished ones already counted today, then leftovers from
    earlier days, then fresh ones, up to the daily limit, mixed together."""
    pile = new_pile(student)
    leftover = pile["leftover"][: pile["allowance"]]
    fresh = pick_new_cards(student, pile["allowance"] - len(leftover))
    cards = pile["continuing"] + leftover + fresh
    random.shuffle(cards)
    return cards


def _review_queue(student, deck, now) -> list:
    cards = [s.card for s in _due_states(student, now).select_related("card")]
    random.shuffle(cards)
    return cards


def _practice_queue(student, deck, now) -> list:
    if deck is None:
        raise StudyModeUnavailable("Choose a deck for extra practice.")
    if not is_enrolled(student, deck):
        raise StudyModeUnavailable("Add this deck to My decks first.")
    if _due_states(student, now).exists():
        raise StudyModeUnavailable("Finish your due reviews before extra practice.")
    learned = deck.cards.filter(is_active=True, states__student=student, states__fsrs_state=CardState.FSRSState.REVIEW)
    cards = list(learned)
    random.shuffle(cards)
    return cards


QUEUES = {
    StudySession.Mode.NEW: _new_queue,
    StudySession.Mode.REVIEW: _review_queue,
    StudySession.Mode.PRACTICE: _practice_queue,
}


def build_queue(student, mode: str, deck: Deck | None = None):
    """Return (session, cards) for a study mode:

    new       unfinished new cards, plus fresh ones from all of 'My decks' (spread
              evenly) within the daily limit
    review    every due learned card from all of 'My decks', mixed together
    practice  (one deck) learned cards only, unlocked when no reviews are due.
              Answers are logged but don't change the FSRS schedule.
    """
    if mode not in QUEUES:
        raise StudyModeUnavailable(f"Unknown study mode '{mode}'.")
    if mode != StudySession.Mode.PRACTICE:
        deck = None  # New and Review mix all of My decks
    cards = QUEUES[mode](student, deck, timezone.now())
    for c in cards:
        c.is_new = mode == StudySession.Mode.NEW
    if mode == StudySession.Mode.NEW:
        mark_progress(student, cards)
    session = StudySession.objects.create(student=student, deck=deck, mode=mode)
    return session, cards


@transaction.atomic
def record_practice(student, card: Card, rating: int, response_ms=None, session=None, reading_shown=False,
                    client_id=None) -> Review:
    """Log an extra-practice answer without touching the FSRS schedule."""
    state = CardState.objects.filter(student=student, card=card).first()
    now = timezone.now()
    return Review.objects.create(
        student=student,
        card=card,
        deck_id=card.deck_id,
        session=session,
        rating=rating,
        response_ms=response_ms,
        reading_shown=reading_shown,
        is_practice=True,
        client_id=client_id,
        interval_before=state.interval_days if state else 0,
        interval_after=state.interval_days if state else 0,
        stability_before=state.stability if state else None,
        stability_after=state.stability if state else None,
        difficulty_before=state.difficulty if state else None,
        difficulty_after=state.difficulty if state else None,
        retrievability=round(srs.retrievability_now(state, now), 4) if state and state.stability else None,
        reviewed_at=now,
    )


@transaction.atomic
def record_review(student, card: Card, rating: int, response_ms=None, session=None, reading_shown=False,
                  client_id=None) -> Review:
    state, created = CardState.objects.select_for_update().get_or_create(student=student, card=card)
    was_new = state.total_reviews == 0
    was_in_review = state.fsrs_state == CardState.FSRSState.REVIEW
    before_interval = state.interval_days
    now = timezone.now()

    fsrs_card = srs.FSRSCard() if was_new else srs.to_fsrs(
        state.fsrs_state, state.step, state.stability, state.difficulty, state.due_at, state.last_reviewed_at
    )
    result = srs.review(fsrs_card, rating, now, response_ms, zone=student.study_zone)
    new = result.card

    state.fsrs_state = new.state.value
    state.step = new.step
    state.stability = new.stability
    state.difficulty = new.difficulty
    state.due_at = new.due
    state.last_reviewed_at = now
    state.interval_days = round((new.due - now).total_seconds() / 86400, 5)
    if rating == Review.Rating.AGAIN:
        state.reps = 0
        state.lapses += 1 if was_in_review else 0
    else:
        state.reps += 1
    state.total_reviews += 1
    state.save()

    return Review.objects.create(
        student=student,
        card=card,
        deck_id=card.deck_id,
        session=session,
        rating=rating,
        response_ms=response_ms,
        reading_shown=reading_shown,
        was_new=was_new,
        client_id=client_id,
        interval_before=before_interval,
        interval_after=state.interval_days,
        stability_before=result.stability_before,
        stability_after=new.stability,
        difficulty_before=result.difficulty_before,
        difficulty_after=new.difficulty,
        retrievability=result.retrievability,
        reviewed_at=now,
    )
