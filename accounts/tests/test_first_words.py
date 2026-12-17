"""The words a free-trial visitor can read after their first sets of kana cards."""

from accounts.first_words import first_words
from flashcards.management.commands.seed_decks import GOJUON, to_katakana

FIRST_FOUR_SETS = {kana for kana, _ in GOJUON[:20]}
READABLE = FIRST_FOUR_SETS | {to_katakana(k) for k in FIRST_FOUR_SETS}


def test_every_word_uses_only_the_first_four_sets_of_kana():
    unreadable = [w["text"] for w in first_words() if not set(w["text"]) <= READABLE]
    assert unreadable == []


def test_sound_effects_come_first_in_both_scripts():
    words = first_words()
    sounds = [w for w in words if w["sound"]]
    assert words[:len(sounds)] == sounds
    assert "くすくす" in [w["text"] for w in sounds] and "クスクス" in [w["text"] for w in sounds]


def test_every_set_has_a_sound_effect_of_its_own():
    sets = [{k for k, _ in GOJUON[n:n + 5]} for n in range(0, 20, 5)]
    for n, newest in enumerate(sets):
        known = set().union(*sets[:n + 1])
        assert any(w["sound"] and set(w["text"]) <= known and set(w["text"]) & newest for w in first_words())


def test_each_word_has_romaji_and_a_meaning():
    assert all(w["romaji"] and w["meaning"] for w in first_words())
