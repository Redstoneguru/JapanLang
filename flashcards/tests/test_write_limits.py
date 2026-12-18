"""Hourly write limits for free accounts (flashcards/write_limits.py)."""

import pytest

from flashcards import write_limits
from flashcards.write_limits import PER_HOUR, allows_write

from .helpers import api_for, make_deck, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture
def small_limits(monkeypatch):
    """Two of each, so a test can reach the limit quickly."""
    limits = {kind: write_limits.RateLimit(f"test-{kind}", per_hour=2) for kind in PER_HOUR}
    monkeypatch.setattr(write_limits, "LIMITS", limits)


def test_each_account_has_its_own_allowance(small_limits):
    mia, ben = make_user("mia"), make_user("ben")
    assert [allows_write(mia, "reviews") for _ in range(3)] == [True, True, False]
    assert allows_write(ben, "reviews")


def test_the_tutor_has_no_limit(small_limits):
    tutor = make_user("sensei", role="tutor")
    assert all(allows_write(tutor, "card-saves") for _ in range(5))


def test_saving_cards_too_often_is_refused_with_429(small_limits):
    mia = make_user()
    deck, api = make_deck("Mine", 0, owner=mia), api_for(mia)
    codes = [api.put(f"/api/decks/{deck.pk}/cards/", [], format="json").status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_starting_sessions_too_often_is_refused(small_limits):
    api = api_for(make_user())
    codes = [api.post("/api/study/", {"mode": "review"}, format="json").status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_making_decks_too_often_is_refused_on_the_page_too(small_limits, client):
    mia = make_user()
    client.force_login(mia)
    for n in range(2):
        assert client.post("/decks/new/", {"title": f"d{n}"}).status_code == 302
    response = client.post("/decks/new/", {"title": "one more"})
    assert response.status_code == 200 and write_limits.TOO_FAST in response.content.decode().replace("&#x27;", "'")
