"""The tutor's Decks page leaves out free learners' own decks (it never lists them)."""

import pytest
from django.db import connection
from django.test import Client
from django.test.utils import CaptureQueriesContext

from .helpers import make_deck, make_user

pytestmark = pytest.mark.django_db


def tutor_client() -> Client:
    client = Client()
    client.force_login(make_user("sensei", role="tutor"))
    client.get("/decks/")  # warm up: the first page view loads settings and the session
    return client


def queries_for(client) -> int:
    with CaptureQueriesContext(connection) as queries:
        client.get("/decks/")
    return len(queries)


def add_learner_decks(start: int, count: int) -> None:
    for n in range(start, start + count):
        make_deck(f"d{n}", 1, owner=make_user(f"learner{n}"))


def test_students_decks_are_listed_and_learners_are_not():
    make_deck("Kai's verbs", 1, owner=make_user("kai", role="student"))
    make_deck("Mia's secret deck", 1, owner=make_user("mia"))
    page = tutor_client().get("/decks/").content.decode()
    assert "Kai&#x27;s verbs" in page and "secret deck" not in page


def test_more_learner_decks_dont_add_queries():
    client = tutor_client()
    add_learner_decks(0, 3)
    few = queries_for(client)
    add_learner_decks(3, 10)
    assert queries_for(client) == few
