"""Weeks of a simulated learner studying through the API, on a moving clock across a
daylight-saving change, with skipped days, late-night sessions, abandoned sessions, a
lowered limit and a deck removed and added back. After every step the promises hold:

- the home counts match what the Review and New sessions then offer
- Review offers only due, learned cards; New only unseen or unfinished ones
- a finished Review or New session leaves nothing more of that kind for now
- no study day takes on more new cards than its limit
- the server sends a new card back until it's learned, and a forgotten review card
  back until it's answered correctly
- rebuilding from the log gives the same schedule as the live one
"""

import random
from collections import defaultdict
from datetime import timedelta
from unittest.mock import patch

import pytest
from django.core.management import call_command

from flashcards import services, srs
from flashcards.models import CardState, Review, StudySession

from .helpers import LA, LEARNING, api_for, local, make_deck, make_user

pytestmark = pytest.mark.django_db
DAYS = 28
MAX_ANSWERS_PER_CARD = 25
RELEARNING = CardState.FSRSState.RELEARNING


class Clock:
    """A clock the test moves forward; every timezone.now() reads it."""

    def __init__(self, start):
        self.now = start

    def tick(self, seconds=6):
        self.now += timedelta(seconds=seconds)


class Learner:
    def __init__(self, seed, clock):
        self.rng, self.clock = random.Random(seed), clock
        self.user = make_user(f"sim{seed}", time_zone="America/Los_Angeles")
        self.user.new_cards_per_day = 6
        self.user.save()
        self.client = api_for(self.user)
        self.decks = [make_deck("A", 30, enroll=self.user), make_deck("B", 12, enroll=self.user)]
        self.limits = defaultdict(int)  # study day -> the highest limit that day

    def get(self, url):
        return self.client.get(url).json()

    def post(self, url, body):
        response = self.client.post(url, body, format="json")
        assert response.status_code in (200, 201), response.content
        self.clock.tick()
        return response.json()

    def today(self):
        return srs.study_date(self.clock.now, LA)

    def note_limit(self):
        self.limits[self.today()] = max(self.limits[self.today()], self.user.new_cards_per_day)

    def answer(self, card_id, session):
        rating = 3 if self.rng.random() < 0.8 else 1
        return self.post("/api/reviews/", {"card": card_id, "session": session, "rating": rating})["requeue"]

    def study(self, mode, check, stop_after=None):
        """Studies like the page does: requeued cards go back in the pile. check(cards) runs
        on the cards offered, before any is answered."""
        summary, self.started = self.get("/api/study/summary/"), self.clock.now
        data = self.post("/api/study/", {"mode": mode, "time_zone": "America/Los_Angeles"})
        check(self, data["cards"], summary)
        pile, answers = [c["id"] for c in data["cards"]], defaultdict(int)
        while pile and (stop_after is None or sum(answers.values()) < stop_after):
            card = pile.pop(0)
            answers[card] += 1
            assert answers[card] <= MAX_ANSWERS_PER_CARD
            if self.answer(card, data["session"]):
                pile.insert(min(len(pile), self.rng.randint(0, 3)), card)
        self.post(f"/api/sessions/{data['session']}/end/", {"finished": stop_after is None})


def check_review(learner, offered, summary):
    assert len(offered) == summary["due"]
    states = CardState.objects.filter(student=learner.user, card_id__in=[c["id"] for c in offered])
    assert all(s.fsrs_state != LEARNING and s.due_at <= learner.clock.now for s in states)
    assert not any(c["is_new"] for c in offered)


def check_new(learner, offered, summary):
    assert len(offered) == summary["new"]
    ids = [c["id"] for c in offered]
    assert len(ids) == len(set(ids))
    learned = CardState.objects.filter(student=learner.user, card_id__in=ids).exclude(fsrs_state=LEARNING)
    assert not learned.exists() and all(c["is_new"] for c in offered)


def sitting(learner, abandon=False):
    """One sitting: Review first, then New, checking the counts against each session."""
    learner.note_limit()
    learner.study("review", check_review)
    # Everything due at the start was answered, and every forgotten card was got right.
    assert not services._due_states(learner.user, learner.started).exists()
    assert not CardState.objects.filter(student=learner.user, fsrs_state=RELEARNING).exists()
    learner.study("new", check_new, stop_after=3 if abandon else None)
    if not abandon:
        assert learner.get("/api/study/summary/")["new"] == 0


def events(learner, day):
    """What changes on some days: a lowered limit, a deck removed and added back."""
    deck_b = learner.decks[1].pk
    if day == 9:
        learner.user.new_cards_per_day = 3
        learner.user.save()
    if day == 14:
        learner.client.delete(f"/api/decks/{deck_b}/enroll/")
    if day == 19:
        learner.post(f"/api/decks/{deck_b}/enroll/", {})


def live_day(learner, clock, day):
    clock.now = local("2027-03-01 19:30") + timedelta(days=day, minutes=learner.rng.randint(0, 120))
    events(learner, day)
    if day % 7 == 3:
        return  # a day off: reviews pile up
    sitting(learner, abandon=day % 5 == 1)
    if day % 4 == 0:  # back after midnight: still the same study day
        clock.now = clock.now.replace(hour=0) + timedelta(days=1, hours=9, minutes=30)  # 1:30-3:30am in LA
        sitting(learner)


def new_cards_by_day(learner) -> dict:
    """How many cards each study day took on as new cards, from the log."""
    reviews = Review.objects.filter(student=learner.user, is_practice=False).select_related("session")
    days = defaultdict(set)
    for r in reviews:
        if r.was_new or (r.session and r.session.mode == StudySession.Mode.NEW):
            days[srs.study_date(r.reviewed_at, LA)].add(r.card_id)
    return {day: len(cards) for day, cards in days.items()}


def snapshot(learner) -> dict:
    states = CardState.objects.filter(student=learner.user)
    return {s.card_id: (s.fsrs_state, s.step, s.lapses, s.reps, s.total_reviews, s.due_at) for s in states}


@pytest.mark.parametrize("seed", range(3))
def test_weeks_of_study_keep_every_promise(seed):
    random.seed(seed)  # the server shuffles each queue
    clock = Clock(local("2027-03-01 19:30"))
    with patch("django.utils.timezone.now", side_effect=lambda: clock.now):
        learner = Learner(seed, clock)
        for day in range(DAYS):
            live_day(learner, clock, day)
        for day, count in new_cards_by_day(learner).items():
            assert count <= learner.limits[day], (day, count, learner.limits[day])
        assert Review.objects.filter(student=learner.user).count() > 200
        live = snapshot(learner)
        call_command("rebuild_schedules", stdout=open("/dev/null", "w"))
        assert snapshot(learner) == live
