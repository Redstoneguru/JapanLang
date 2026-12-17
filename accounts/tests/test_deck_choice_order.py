"""The picked decks come in learning order: Hiragana (the default), then Katakana, then the
rest by title. The free trial's cards come from the first, so someone who reads hiragana and
keeps the ticked Katakana starts on Katakana even if they also pick JLPT N5."""

import json
from types import SimpleNamespace

import pytest
from django.test import Client

from accounts.deck_choice import DeckChoice
from flashcards.models import Deck

pytestmark = pytest.mark.django_db


@pytest.fixture
def decks(db) -> dict:
    made = {title: Deck.objects.create(title=title, is_library=True, is_default=title == "Hiragana")
            for title in ("Hiragana", "Katakana", "JLPT N5 Core Vocabulary", "Everyday Phrases")}
    for deck in made.values():
        deck.cards.create(front=f"{deck.title} card", back="back")
    return made


def titles_for(picked) -> list[str]:
    choice = DeckChoice(SimpleNamespace(session={}))
    choice.save([d.pk for d in picked])
    return [d.title for d in choice.decks()]


def test_katakana_comes_before_other_decks(decks):
    picked = [decks["JLPT N5 Core Vocabulary"], decks["Katakana"], decks["Everyday Phrases"]]
    assert titles_for(picked) == ["Katakana", "Everyday Phrases", "JLPT N5 Core Vocabulary"]


def test_hiragana_still_comes_first(decks):
    assert titles_for([decks["Katakana"], decks["Hiragana"]]) == ["Hiragana", "Katakana"]


def test_without_katakana_the_rest_go_by_title(decks):
    picked = [decks["JLPT N5 Core Vocabulary"], decks["Everyday Phrases"]]
    assert titles_for(picked) == ["Everyday Phrases", "JLPT N5 Core Vocabulary"]


def test_a_kana_reader_s_trial_starts_on_katakana(decks):
    c = Client()
    c.post("/start/decks/?knows=kana", {"decks": [decks["JLPT N5 Core Vocabulary"].pk, decks["Katakana"].pk]})
    page = c.get("/start/study/").content.decode()
    raw = page.split('id="trial-cards"', 1)[1].split(">", 1)[1].split("</script>", 1)[0]
    assert {card["deck_title"] for card in json.loads(raw)} == {"Katakana"}
