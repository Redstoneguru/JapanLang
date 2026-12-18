"""Rebuilding schedules from the review log (flashcards/replay.py, `manage.py rebuild_schedules`):
the rebuilt states match the live ones, practice is skipped, and the log itself is kept."""

import io
from datetime import timedelta

import pytest
from django.core.management import call_command
from django.utils import timezone

from flashcards import services
from flashcards.models import CardState, Review, StudySession
from flashcards.replay import replay_all

from .helpers import FORGOT, GOT_IT, TOKYO, clock, local, make_deck, make_user, new_session

pytestmark = pytest.mark.django_db
FIELDS = ("fsrs_state", "step", "reps", "lapses", "total_reviews", "due_at", "last_reviewed_at")


@pytest.fixture
def mia():
    return make_user("mia")


def study(student, card, ratings, start):
    """Answer `card` with each rating, each time when it next comes due."""
    when = start
    for rating in ratings:
        with clock(when):
            services.record_review(student, card, rating, session=new_session(student))
        when = CardState.objects.get(student=student, card=card).due_at


def snapshot() -> dict:
    return {(s.student_id, s.card_id): s for s in CardState.objects.all()}


def assert_same(before: dict, after: dict):
    assert before.keys() == after.keys()
    for key, live in before.items():
        rebuilt = after[key]
        assert [getattr(rebuilt, f) for f in FIELDS] == [getattr(live, f) for f in FIELDS], key
        assert rebuilt.stability == pytest.approx(live.stability) and rebuilt.difficulty == pytest.approx(live.difficulty)
        assert rebuilt.interval_days == pytest.approx(live.interval_days, abs=1e-4)


def rebuild() -> str:
    out = io.StringIO()
    call_command("rebuild_schedules", stdout=out)
    return out.getvalue()


def test_rebuild_matches_live_states_for_many_patterns(mia):
    ben = make_user("ben")
    deck = make_deck("A", 4)
    patterns = [[GOT_IT, GOT_IT, GOT_IT], [FORGOT, GOT_IT, GOT_IT, FORGOT, GOT_IT], [GOT_IT], [FORGOT, FORGOT]]
    start = timezone.now() - timedelta(days=90)
    for card, pattern in zip(deck.cards.order_by("position"), patterns):
        study(mia, card, pattern, start)
        study(ben, card, pattern[::-1], start)
    live = snapshot()
    rebuild()
    assert_same(live, snapshot())


def test_rebuild_recreates_deleted_states(mia):
    card = make_deck("A", 1).cards.get()
    study(mia, card, [GOT_IT, GOT_IT, FORGOT], timezone.now() - timedelta(days=20))
    live = snapshot()
    CardState.objects.all().delete()
    rebuild()
    assert_same(live, snapshot())


def test_rebuild_skips_practice(mia):
    deck = make_deck("A", 1)
    card = deck.cards.get()
    study(mia, card, [GOT_IT, GOT_IT], timezone.now() - timedelta(days=5))
    practice = StudySession.objects.create(student=mia, mode=StudySession.Mode.PRACTICE, deck=deck)
    for _ in range(3):
        services.record_practice(mia, card, FORGOT, session=practice)
    live = snapshot()
    rebuild()
    assert_same(live, snapshot())


def test_rebuild_uses_each_students_zone_for_the_next_day(mia):
    mia.time_zone = "Asia/Tokyo"
    mia.save()
    card = make_deck("A", 1).cards.get()
    study(mia, card, [GOT_IT, GOT_IT], local("2027-01-05 23:00", TOKYO))
    rebuild()
    assert CardState.objects.get().due_at == local("2027-01-06 04:00", TOKYO)


def test_rebuild_is_idempotent_and_never_changes_answers(mia):
    card = make_deck("A", 1).cards.get()
    study(mia, card, [FORGOT, GOT_IT, GOT_IT, GOT_IT], timezone.now() - timedelta(days=30))
    answers = list(Review.objects.order_by("id").values_list("rating", "reviewed_at", "response_ms", "was_new"))
    rebuild()
    once = snapshot()
    rebuild()
    assert_same(once, snapshot())
    assert list(Review.objects.order_by("id").values_list("rating", "reviewed_at", "response_ms", "was_new")) == answers


def test_rebuild_rewrites_the_derived_numbers_in_the_log(mia):
    card = make_deck("A", 1).cards.get()
    study(mia, card, [GOT_IT, GOT_IT, GOT_IT], timezone.now() - timedelta(days=30))
    expected = list(Review.objects.order_by("id").values_list("stability_after", "retrievability"))
    Review.objects.update(stability_after=None, retrievability=None)
    rebuild()
    rebuilt = list(Review.objects.order_by("id").values_list("stability_after", "retrievability"))
    assert [s for s, _ in rebuilt] == pytest.approx([s for s, _ in expected])


def test_rebuild_reports_what_it_did(mia):
    card = make_deck("A", 1).cards.get()
    study(mia, card, [GOT_IT, GOT_IT], timezone.now() - timedelta(days=3))
    out = rebuild()
    assert "Replayed 2 reviews across 1 student-card pairs." in out and "Schedules rebuilt." in out


def test_rebuild_with_no_history_does_nothing():
    assert replay_all(Review, CardState) == 0
