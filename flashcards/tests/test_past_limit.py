"""More new cards started today than the daily limit (a long free trial saved at sign-up, or a
lowered limit) reads as such on the home page, never as "20 of 10" or "today's 10 done"."""

from html import unescape

import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client

from flashcards import services
from flashcards.models import Deck, StudySession

pytestmark = pytest.mark.django_db


@pytest.fixture
def aiko(db):
    call_command("seed_decks", stdout=open("/dev/null", "w"))
    user = get_user_model().objects.create_user("aiko", password="pw", role="learner", display_name="Aiko")
    user.new_cards_per_day = 10
    user.save()
    return user


def start_today(student, count: int) -> None:
    session = StudySession.objects.create(student=student, mode=StudySession.Mode.NEW)
    for card in Deck.objects.get(title="Hiragana").cards.all()[:count]:
        for _ in range(2):  # two "Got it"s in a row: learned
            services.record_review(student, card, 3, session=session)


def home(student) -> str:
    c = Client()
    c.force_login(student)
    return " ".join(unescape(c.get("/").content.decode()).split())


def test_summary_says_when_today_is_past_the_limit(aiko):
    start_today(aiko, 12)
    summary = services.study_summary(aiko)
    assert summary["past_limit"] and summary["new_learned_today"] == 12


def test_at_the_limit_is_not_past_it(aiko):
    start_today(aiko, 10)
    assert services.study_summary(aiko)["past_limit"] is False


def test_home_page_wording_past_the_limit(aiko):
    start_today(aiko, 12)
    page = home(aiko)
    assert "12 new cards started today, past your daily 10" in page and "12 of 10" not in page
    assert "12 done today, more tomorrow" in page and "today's 10 done" not in page


def test_home_page_wording_at_the_limit(aiko):
    start_today(aiko, 10)
    page = home(aiko)
    assert "10 of 10 new cards started today" in page and "today's 10 done, more tomorrow" in page
