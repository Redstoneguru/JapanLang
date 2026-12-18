"""An answer sent again (a retry after a lost reply) is saved only once."""

import uuid

import pytest

from flashcards import write_limits
from flashcards.models import CardState, Review

from .helpers import GOT_IT, api_for, make_deck, make_user

pytestmark = pytest.mark.django_db


def answer(api, card, client_id=None):
    body = {"card": card.pk, "rating": GOT_IT} | ({"client_id": str(client_id)} if client_id else {})
    return api.post("/api/reviews/", body, format="json")


def test_the_same_client_id_twice_makes_one_review_and_one_schedule_step():
    mia = make_user()
    card, api, cid = make_deck("Vocab", 1, enroll=mia).cards.get(), api_for(mia), uuid.uuid4()
    first, again = answer(api, card, cid), answer(api, card, cid)
    assert first.status_code == again.status_code == 201 and first.json()["id"] == again.json()["id"]
    assert Review.objects.count() == 1 and CardState.objects.get().total_reviews == 1


def test_different_answers_are_all_saved():
    mia = make_user()
    card, api = make_deck("Vocab", 1, enroll=mia).cards.get(), api_for(mia)
    answer(api, card, uuid.uuid4())
    answer(api, card, uuid.uuid4())
    answer(api, card)  # older pages send no id
    assert Review.objects.count() == 3


def test_another_persons_client_id_isnt_theirs_to_reuse():
    mia, ben = make_user("mia"), make_user("ben")
    card, cid = make_deck("Vocab", 1).cards.get(), uuid.uuid4()
    answer(api_for(mia), card, cid)
    assert answer(api_for(ben), card, cid).status_code == 201
    assert Review.objects.filter(student=ben).count() == 1


def test_a_retry_doesnt_use_up_the_hourly_allowance(monkeypatch):
    monkeypatch.setattr(write_limits, "LIMITS", {**write_limits.LIMITS, "reviews": write_limits.RateLimit("t", per_hour=1)})
    mia = make_user()
    card, api, cid = make_deck("Vocab", 1, enroll=mia).cards.get(), api_for(mia), uuid.uuid4()
    assert [answer(api, card, cid).status_code for _ in range(3)] == [201, 201, 201]
