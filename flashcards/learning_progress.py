"""How far a new card is towards being learned, for the dots in a New session: the
"Got it"s in a row it has so far (0 or 1), or 2 once it's learned. "Forgot" starts it over.

It reads FSRS's own learning step (flashcards/srs.py, LEARNING_STEPS): a learning card's
step counts its "Got it"s in a row, and the second one makes it a review card. The free
trial counts the same way in the browser (static/js/trial_rule.js)."""

from .models import CardState

GOT_IT_IN_A_ROW = 2


def progress_of(state: CardState | None) -> int:
    """0 for a card never answered, its step while learning, 2 once learned."""
    if state is None:
        return 0
    if state.fsrs_state == CardState.FSRSState.LEARNING:
        return min(state.step or 0, GOT_IT_IN_A_ROW)
    return GOT_IT_IN_A_ROW


def mark_progress(student, cards) -> None:
    """Set .progress on each card (cards half learned in an earlier session keep theirs)."""
    states = {s.card_id: s for s in CardState.objects.filter(student=student, card__in=cards)}
    for card in cards:
        card.progress = progress_of(states.get(card.id))


def progress_after(review) -> int:
    """The card's progress once this answer is saved."""
    return progress_of(CardState.objects.filter(student_id=review.student_id, card_id=review.card_id).first())
