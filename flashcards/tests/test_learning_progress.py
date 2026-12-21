"""A new card's progress towards learned (flashcards/learning_progress.py): the dots in a
New session. Sent with each card when a New session starts and with each answer in one;
never in Review or Practice."""

import pytest

from flashcards.learning_progress import GOT_IT_IN_A_ROW, progress_of
from flashcards.models import CardState

from .helpers import FORGOT, GOT_IT, LEARNED, LEARNING, RELEARNING, api_for, learn, make_deck, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture
def mia():
    return make_user("mia")


@pytest.fixture
def deck(mia):
    return make_deck("A", 3, enroll=mia)


def start(client, mode):
    return client.post("/api/study/", {"mode": mode}, format="json").json()


def answer(client, card_id, session, rating=GOT_IT):
    return client.post("/api/reviews/", {"card": card_id, "session": session, "rating": rating}, format="json").json()


# ---------- progress_of ----------
def test_a_card_never_answered_has_no_progress():
    assert progress_of(None) == 0


@pytest.mark.parametrize("step, expected", [(None, 0), (0, 0), (1, 1), (5, GOT_IT_IN_A_ROW)])
def test_a_learning_card_counts_its_step(step, expected):
    assert progress_of(CardState(fsrs_state=LEARNING, step=step)) == expected


@pytest.mark.parametrize("fsrs_state", [LEARNED, RELEARNING])
def test_a_learned_card_is_complete(fsrs_state):
    assert progress_of(CardState(fsrs_state=fsrs_state)) == GOT_IT_IN_A_ROW


# ---------- through the API ----------
def test_a_new_session_sends_each_cards_progress(mia, deck):
    cards = start(api_for(mia), "new")["cards"]
    assert [c["progress"] for c in cards] == [0, 0, 0]


def test_got_it_twice_in_a_row_fills_both_dots(mia, deck):
    client = api_for(mia)
    data = start(client, "new")
    card = data["cards"][0]["id"]
    assert answer(client, card, data["session"])["progress"] == 1
    assert answer(client, card, data["session"])["progress"] == 2


def test_forgot_starts_the_dots_over(mia, deck):
    client = api_for(mia)
    data = start(client, "new")
    card = data["cards"][0]["id"]
    answer(client, card, data["session"])
    assert answer(client, card, data["session"], FORGOT)["progress"] == 0


def test_a_card_half_learned_earlier_keeps_its_dot_in_the_next_session(mia, deck):
    client = api_for(mia)
    first = start(client, "new")
    card = first["cards"][0]["id"]
    answer(client, card, first["session"])
    again = start(client, "new")["cards"]
    assert {c["id"]: c["progress"] for c in again}[card] == 1


def test_review_answers_dont_carry_progress(mia, deck):
    learn(mia, deck.cards.first())
    CardState.objects.update(due_at="2000-01-01T00:00:00Z")
    client = api_for(mia)
    data = start(client, "review")
    assert data["cards"][0]["progress"] == 0
    assert "progress" not in answer(client, data["cards"][0]["id"], data["session"])
