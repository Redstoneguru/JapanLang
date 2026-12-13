import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client

from flashcards.models import Deck

User = get_user_model()


@pytest.fixture(autouse=True)
def clear_rate_limits():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def hiragana(db):
    deck = Deck.objects.create(title="Hiragana", is_library=True, is_default=True)
    deck.cards.create(front="あ", back="a")
    return deck


@pytest.fixture
def tutor(db):
    return User.objects.create_user("sensei", email="sensei@example.com", password="pw", role=User.Role.TUTOR)


@pytest.fixture
def learner(db):
    return User.objects.create_user("mia", email="mia@example.com", password="Kana-2027!", role=User.Role.LEARNER,
                                    display_name="Mia")


@pytest.fixture
def student(db):
    return User.objects.create_user("kai", email="kai@example.com", password="pw", role=User.Role.STUDENT)


def client_for(user) -> Client:
    c = Client()
    c.force_login(user)
    return c
