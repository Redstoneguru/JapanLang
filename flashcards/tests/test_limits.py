"""Free accounts can't store unlimited decks or cards; the tutor can."""

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient

from flashcards import limits
from flashcards.models import Deck

pytestmark = pytest.mark.django_db
User = get_user_model()


@pytest.fixture
def learner():
    return User.objects.create_user("mia", email="mia@example.com", password="pw", role=User.Role.LEARNER)


def api(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


def test_deck_cap_for_free_accounts(learner, monkeypatch, client):
    monkeypatch.setattr(limits, "MAX_DECKS", 1)
    Deck.objects.create(title="One", owner=learner)
    assert api(learner).post("/api/decks/", {"title": "Two"}, format="json").status_code == 400
    client.force_login(learner)
    assert client.get("/decks/new/").status_code == 302


def test_tutor_has_no_deck_cap(monkeypatch):
    tutor = User.objects.create_user("sensei", password="pw", role=User.Role.TUTOR)
    monkeypatch.setattr(limits, "MAX_DECKS", 0)
    assert api(tutor).post("/api/decks/", {"title": "Two"}, format="json").status_code == 201


def test_card_cap_per_deck(learner, monkeypatch):
    monkeypatch.setattr(limits, "MAX_CARDS_PER_DECK", 2)
    deck = Deck.objects.create(title="Mine", owner=learner)
    cards = [{"front": f"{n}", "back": "x"} for n in range(3)]
    response = api(learner).put(f"/api/decks/{deck.pk}/cards/", cards, format="json")
    assert response.status_code == 400 and "up to" in response.json()["detail"]


def test_tutor_deck_list_hides_free_learners_decks(learner, client):
    tutor = User.objects.create_user("sensei", password="pw", role=User.Role.TUTOR)
    student = User.objects.create_user("kai", password="pw", role=User.Role.STUDENT)
    Deck.objects.create(title="Learner spam deck", owner=learner)
    Deck.objects.create(title="Kai's verbs", owner=student)
    client.force_login(tutor)
    page = client.get("/decks/").content.decode()
    assert "Kai&#x27;s verbs" in page and "Learner spam deck" not in page
