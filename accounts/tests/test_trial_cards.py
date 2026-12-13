"""Checking the free trial's answers from the browser before they're recorded."""

import json

import pytest
from django.contrib.auth import get_user_model
from django.test import RequestFactory

from accounts.trial_cards import MAX_ANSWERS, SESSION_KEY, TrialCards, learned_count, trial_card_json
from flashcards.models import Deck, Review

User = get_user_model()
pytestmark = pytest.mark.django_db
FORGOT, GOT_IT = 1, 3


@pytest.fixture
def deck():
    d = Deck.objects.create(title="Katakana", is_library=True)
    for n in range(7):
        d.cards.create(front=f"k{n}", back=str(n), position=n, reading=f"r{n}")
    return d


@pytest.fixture
def trial(deck):
    request = RequestFactory().get("/")
    request.session = {}
    t = TrialCards(request)
    t.pick([deck])
    return t


def ids(trial) -> list[int]:
    return trial.session[SESSION_KEY]


def test_pick_takes_the_first_five_active_cards_in_order(deck):
    deck.cards.filter(position=0).update(is_active=False)
    request = RequestFactory().get("/")
    request.session = {}
    cards = TrialCards(request).pick([Deck.objects.create(title="Empty", is_library=True), deck])
    assert [c.front for c in cards] == ["k1", "k2", "k3", "k4", "k5"]


def test_card_json_has_what_the_study_page_shows(deck):
    data = trial_card_json(deck.cards.first())
    assert data["front"] == "k0" and data["reading"] == "r0" and data["deck_title"] == "Katakana" and data["is_new"]


def test_parse_keeps_good_answers(trial):
    raw = json.dumps([{"card": ids(trial)[0], "rating": GOT_IT, "response_ms": 1500, "reading_shown": True}])
    assert trial.parse(raw) == [{"card": ids(trial)[0], "rating": GOT_IT, "response_ms": 1500, "reading_shown": True}]


@pytest.mark.parametrize("bad", [
    "not json", "{}", '"text"', json.dumps([{"card": "1", "rating": 3}]), json.dumps([{"card": 1, "rating": 2}]),
    json.dumps([None, 7, "x"]),
])
def test_parse_drops_nonsense(trial, bad):
    assert trial.parse(bad) == []


def test_parse_drops_cards_outside_the_trial_and_cleans_odd_values(trial, deck):
    outside = deck.cards.get(position=6).pk
    raw = json.dumps([{"card": outside, "rating": 3}, {"card": ids(trial)[1], "rating": 1, "response_ms": -5, "reading_shown": "yes"}])
    assert trial.parse(raw) == [{"card": ids(trial)[1], "rating": FORGOT, "response_ms": None, "reading_shown": False}]


def test_parse_reads_at_most_the_maximum(trial):
    raw = json.dumps([{"card": ids(trial)[0], "rating": 1}] * (MAX_ANSWERS + 20))
    assert len(trial.parse(raw)) == MAX_ANSWERS


def test_learned_means_got_it_twice_in_a_row():
    answers = [{"card": 1, "rating": GOT_IT}, {"card": 1, "rating": FORGOT}, {"card": 1, "rating": GOT_IT},
               {"card": 2, "rating": GOT_IT}, {"card": 2, "rating": GOT_IT}, {"card": 1, "rating": GOT_IT}]
    assert learned_count(answers) == 2
    assert learned_count(answers[:3]) == 0


def test_save_to_records_reviews_and_forgets_the_trial(trial):
    user = User.objects.create_user("mia", password="pw", role="learner")
    raw = json.dumps([{"card": ids(trial)[0], "rating": GOT_IT}] * 2)
    assert trial.save_to(user, raw) == 1
    assert Review.objects.filter(student=user).count() == 2 and SESSION_KEY not in trial.session


def test_save_to_with_nothing_records_nothing(trial):
    user = User.objects.create_user("mia", password="pw", role="learner")
    assert trial.save_to(user, "") == 0 and not Review.objects.exists()
