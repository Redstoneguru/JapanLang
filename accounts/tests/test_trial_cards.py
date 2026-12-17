"""Checking the free trial's answers from the browser before they're recorded."""

import json

import pytest
from django.contrib.auth import get_user_model
from django.test import RequestFactory

from accounts.trial_cards import MAX_ANSWERS, MAX_SETS, SESSION_KEY, TRIAL_SIZE, TrialCards, learned_count, trial_card_json
from flashcards.models import Card, Deck, Review, StudySession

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


def test_pick_takes_the_first_active_cards_in_order_up_to_every_set(deck):
    deck.cards.filter(position=0).update(is_active=False)
    request = RequestFactory().get("/")
    request.session = {}
    trial = TrialCards(request)
    cards = trial.pick([Deck.objects.create(title="Empty", is_library=True), deck])
    assert [c.front for c in cards] == ["k1", "k2", "k3", "k4", "k5", "k6"] and trial.deck_has_more


def test_pick_stops_at_every_set_on_offer(deck):
    for n in range(7, TRIAL_SIZE * MAX_SETS + 3):
        deck.cards.create(front=f"k{n}", back=str(n), position=n)
    request = RequestFactory().get("/")
    request.session = {}
    assert len(TrialCards(request).pick([deck])) == TRIAL_SIZE * MAX_SETS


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
    outside = Deck.objects.create(title="Other", is_library=True).cards.create(front="x", back="x").pk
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


def test_save_to_marks_the_session_as_the_free_trial(trial):
    user = User.objects.create_user("mia", password="pw", role="learner")
    trial.save_to(user, json.dumps([{"card": ids(trial)[0], "rating": GOT_IT}]))
    session = StudySession.objects.get(student=user)
    assert session.from_free_trial and session.mode == StudySession.Mode.NEW


def test_save_to_with_nothing_records_nothing(trial):
    user = User.objects.create_user("mia", password="pw", role="learner")
    assert trial.save_to(user, "") == 0 and not Review.objects.exists()


def test_picking_again_keeps_the_earlier_cards_answerable(trial):
    """The browser keeps a started trial's cards even after other decks are picked."""
    first = ids(trial)
    other = Deck.objects.create(title="Other", is_library=True)
    fresh = other.cards.create(front="x", back="y")
    trial.pick([other])
    assert ids(trial) == first + [fresh.pk]
    raw = json.dumps([{"card": first[0], "rating": GOT_IT}, {"card": fresh.pk, "rating": GOT_IT}])
    assert [a["card"] for a in trial.parse(raw)] == [first[0], fresh.pk]


def test_picking_the_same_deck_again_adds_nothing(trial, deck):
    first = ids(trial)
    trial.pick([deck])
    assert ids(trial) == first


def test_save_to_skips_answers_for_deleted_cards(trial):
    user = User.objects.create_user("mia", password="pw")
    gone, kept = ids(trial)[:2]
    Card.objects.filter(pk=gone).delete()
    raw = json.dumps([{"card": c, "rating": GOT_IT} for c in (gone, gone, kept, kept)])
    assert trial.save_to(user, raw) == 1
    assert list(Review.objects.values_list("card_id", flat=True)) == [kept, kept]


def test_save_to_with_only_deleted_cards_records_nothing(trial):
    user = User.objects.create_user("mia", password="pw")
    Card.objects.filter(pk=ids(trial)[0]).delete()
    raw = json.dumps([{"card": ids(trial)[0], "rating": GOT_IT}])
    assert trial.save_to(user, raw) == 0 and not Review.objects.exists()
