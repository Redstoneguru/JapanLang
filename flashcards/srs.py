"""Spaced-repetition scheduling with FSRS (Free Spaced Repetition Scheduler).

FSRS is the open-source, machine-learning-based scheduler Anki now uses
(py-fsrs, MIT license: https://github.com/open-spaced-repetition/py-fsrs).
For every student x card it tracks:

  stability   - days until the chance of remembering drops to ~90%
  difficulty  - 1 (easy) .. 10 (hard), how hard this card is for this student
  state       - Learning, Review, or Relearning (after a lapse)

Students only see two buttons, which map to FSRS ratings:

  Forgot  -> Again (1)
  Got it  -> Good  (3)

The API still accepts Hard (2) and Easy (4), so finer grading (for example,
inferring them from answer speed) can be added later without changing data.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from functools import lru_cache

from django.conf import settings
from fsrs import Card as FSRSCard
from fsrs import Rating, Scheduler, State

# New cards: "Got it" brings the card back once more ~10 minutes later (usually
# in the same session) before it graduates to multi-day intervals; "Forgot"
# brings it back in ~1 minute. A forgotten review card is re-checked after
# ~10 minutes. These are FSRS's (and Anki's) defaults.
LEARNING_STEPS = (timedelta(minutes=1), timedelta(minutes=10))
RELEARNING_STEPS = (timedelta(minutes=10),)


@lru_cache(maxsize=4)
def _scheduler(fuzz: bool) -> Scheduler:
    kwargs = dict(
        desired_retention=settings.FSRS_DESIRED_RETENTION,
        learning_steps=LEARNING_STEPS,
        relearning_steps=RELEARNING_STEPS,
        enable_fuzzing=fuzz,
    )
    if settings.FSRS_PARAMETERS:
        kwargs["parameters"] = settings.FSRS_PARAMETERS
    return Scheduler(**kwargs)


def get_scheduler(fuzz: bool | None = None) -> Scheduler:
    """Fuzzing adds a little randomness to intervals so cards learned together
    don't all come due on the same day. Turned off for history replays/tests."""
    return _scheduler(settings.FSRS_FUZZ if fuzz is None else fuzz)


@dataclass
class ReviewResult:
    card: FSRSCard
    retrievability: float | None  # predicted chance of recall just before this review
    stability_before: float | None
    difficulty_before: float | None


def to_fsrs(fsrs_state, step, stability, difficulty, due_at, last_reviewed_at) -> FSRSCard:
    return FSRSCard(
        state=State(fsrs_state),
        step=step,
        stability=stability,
        difficulty=difficulty,
        due=due_at,
        last_review=last_reviewed_at,
    )


def review(card: FSRSCard, rating: int, when: datetime, response_ms=None, scheduler=None) -> ReviewResult:
    scheduler = scheduler or get_scheduler()
    retrievability = None
    if card.stability is not None and card.last_review is not None:
        retrievability = round(scheduler.get_card_retrievability(card, when), 4)
    before_s, before_d = card.stability, card.difficulty
    new_card, _log = scheduler.review_card(card, Rating(rating), when, response_ms)
    return ReviewResult(new_card, retrievability, before_s, before_d)


def retrievability_now(state, when: datetime) -> float | None:
    """Predicted probability that the student would recall this card right now."""
    if state.stability is None or state.last_reviewed_at is None:
        return None
    card = to_fsrs(state.fsrs_state, state.step, state.stability, state.difficulty, state.due_at, state.last_reviewed_at)
    return get_scheduler(fuzz=False).get_card_retrievability(card, when)
