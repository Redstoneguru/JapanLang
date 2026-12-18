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
from datetime import UTC, date, datetime, time, timedelta
from functools import lru_cache

from django.conf import settings
from django.utils import timezone
from fsrs import Card as FSRSCard
from fsrs import Rating, Scheduler, State

# New cards: "Got it" makes the card due once more ~10 minutes later and
# "Forgot" ~1 minute later; the New session shows those again straight away
# (see flashcards/api.py). Two "Got it"s in a row graduate the card, and it's
# due the next day (see first_day_cap). A forgotten learned card comes back in
# the same Review session until it's answered correctly; if the session is left
# first, it's due for a re-check ~10 minutes later, in the next Review session.
LEARNING_STEPS = (timedelta(minutes=1), timedelta(minutes=10))
RELEARNING_STEPS = (timedelta(minutes=10),)

# A study day starts at 4am (server time zone), so late-night study counts as
# the evening before.
DAY_STARTS_AT = time(4)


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


def review(card: FSRSCard, rating: int, when: datetime, response_ms=None, scheduler=None, zone=None) -> ReviewResult:
    """zone: the student's time zone, for the next-day rule (default: the server's)."""
    scheduler = scheduler or get_scheduler()
    retrievability = None
    if card.stability is not None and card.last_review is not None:
        retrievability = round(scheduler.get_card_retrievability(card, when), 4)
    before_s, before_d = card.stability, card.difficulty
    was_learning = card.state == State.Learning
    new_card, _log = scheduler.review_card(card, Rating(rating), when, response_ms)
    return ReviewResult(first_day_cap(was_learning, new_card, when, zone), retrievability, before_s, before_d)


def study_date(when: datetime, zone=None) -> date:
    """The study day `when` falls in: days run from 4am to 4am on the student's clock
    (default: the server's), so studying after midnight counts as the evening before."""
    local = timezone.localtime(when, zone or timezone.get_default_timezone())
    return (local - timedelta(hours=DAY_STARTS_AT.hour, minutes=DAY_STARTS_AT.minute)).date()


def _study_day_start(when: datetime, days_later: int, zone=None) -> datetime:
    zone = zone or timezone.get_default_timezone()
    day = study_date(when, zone) + timedelta(days=days_later)
    return datetime.combine(day, DAY_STARTS_AT, tzinfo=zone).astimezone(UTC)


def study_day_start(when: datetime, zone=None) -> datetime:
    """The start (4am on the student's clock, in UTC) of the study day `when` falls in."""
    return _study_day_start(when, 0, zone)


def next_study_day(when: datetime, zone=None) -> datetime:
    """The start (4am on the student's clock) of the next study day, in UTC (as FSRS needs)."""
    return _study_day_start(when, 1, zone)


def first_day_cap(was_learning: bool, card: FSRSCard, when: datetime, zone=None) -> FSRSCard:
    """A new card that just finished learning is due the next study day, not after
    FSRS's first gap (usually 2 days). Its stability and difficulty are unchanged."""
    if was_learning and card.state == State.Review:
        card.due = min(card.due, next_study_day(when, zone))
    return card


def retrievability_now(state, when: datetime) -> float | None:
    """Predicted probability that the student would recall this card right now."""
    if state.stability is None or state.last_reviewed_at is None:
        return None
    card = to_fsrs(state.fsrs_state, state.step, state.stability, state.difficulty, state.due_at, state.last_reviewed_at)
    return get_scheduler(fuzz=False).get_card_retrievability(card, when)
