"""The "Get a head start before your lesson" card on a booked trial's page."""

import re
from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from flashcards.models import Deck
from scheduling.head_start import HeadStart
from scheduling.models import Lesson, Prospect

pytestmark = pytest.mark.django_db
CARD = "Get a head start before your lesson"


@pytest.fixture
def hiragana():
    return Deck.objects.create(title="Hiragana", is_library=True, is_default=True)


def trial(status=Lesson.Status.SCHEDULED, level=""):
    start = timezone.now() + timedelta(days=2)
    prospect = Prospect.objects.create(name="Mia", email="mia@example.com", level=level)
    return Lesson.objects.create(start=start, end=start + timedelta(minutes=15), kind=Lesson.Kind.TRIAL,
                                 status=status, prospect=prospect, hold_until=timezone.now() + timedelta(minutes=30))


def page(client, lesson, query="?confirmed=1") -> str:
    return client.get(reverse("trial_manage", args=[lesson.manage_token]) + query).content.decode()


def test_the_booked_page_offers_hiragana_flashcards(client, hiragana):
    html = page(client, trial())
    assert CARD in html and f'name="decks" value="{hiragana.pk}"' in html
    assert f'action="{reverse("deck_picker")}"' in html


def test_the_button_goes_straight_to_the_first_cards(client, hiragana):
    page(client, trial())
    response = client.post(reverse("deck_picker"), {"decks": [hiragana.pk]})
    assert response["Location"] == reverse("study_preview")


def test_only_default_library_decks_are_offered(client, hiragana):
    other = Deck.objects.create(title="Katakana", is_library=True)
    assert f'value="{other.pk}"' not in page(client, trial())


def test_a_logged_in_visitor_does_not_see_the_card(client, hiragana):
    client.force_login(User.objects.create_user("mia", password="pw", role=User.Role.LEARNER))
    assert CARD not in page(client, trial())


def test_a_cancelled_trial_does_not_show_the_card(client, hiragana):
    assert CARD not in page(client, trial(Lesson.Status.CANCELLED), query="")


def test_a_trial_waiting_for_confirmation_does_not_show_the_card(client, hiragana):
    assert CARD not in page(client, trial(Lesson.Status.PENDING), query="")


def primary_button(html) -> str:
    """Which head-start button is the primary one: "learn" or "all"."""
    found = re.findall(r'class="btn primary[^"]*"[^>]*data-head-start="(\w+)"', html)
    assert len(found) == 1, found
    return found[0]


@pytest.mark.parametrize("level", ["", Prospect.Level.NONE])
def test_a_complete_beginner_starts_learning_first_and_can_see_all_decks(client, hiragana, level):
    html = page(client, trial(level=level))
    assert primary_button(html) == "learn"
    assert "Start learning Hiragana" in html and "See all decks" in html
    assert f'href="{reverse("deck_picker")}"' in html and "Learn your first Hiragana characters" in html


@pytest.mark.parametrize("level", [Prospect.Level.KANA, Prospect.Level.BEGINNER, Prospect.Level.ADVANCED])
def test_someone_past_hiragana_sees_all_decks_first_and_can_still_start_hiragana(client, hiragana, level):
    html = page(client, trial(level=level))
    assert primary_button(html) == "all" and 'class="btn primary is-first"' in html
    assert f'name="decks" value="{hiragana.pk}"' in html and "Start learning Hiragana" in html
    assert "vocabulary, phrases, kana and more" in html


def test_without_a_default_deck_only_see_all_decks_shows(client):
    html = page(client, trial())
    assert primary_button(html) == "all" and 'name="decks"' not in html and "Start learning" not in html


@pytest.mark.parametrize("level, learn_first", [("", True), (Prospect.Level.NONE, True), (Prospect.Level.KANA, False)])
def test_start_learning_first_follows_the_level(rf, level, learn_first):
    assert HeadStart(rf.get("/"), trial(level=level)).start_learning_first is learn_first


def test_a_trial_without_a_prospect_counts_as_starting_from_scratch(rf, hiragana):
    lesson = trial()
    lesson.prospect = None
    assert HeadStart(rf.get("/"), lesson).start_learning_first and HeadStart(rf.get("/"), lesson).decks == [hiragana]
