"""Checks on the guide content: counts, no duplicates, valid labels."""

import pytest

from magnets.content import role, sfx, words

VERDICTS = {"safe", "careful", "avoid"}
REAL_LEVELS = {"everyday", "sometimes", "manga"}


def all_sfx():
    return [item for g in sfx.CONTENT["groups"] for item in g["items"]]


def all_words():
    return [item for g in words.GROUPS for item in g["items"]]


def test_there_are_exactly_50_sound_effects():
    assert len(all_sfx()) == 50


def test_sound_effects_are_unique():
    names = [item["word"] for item in all_sfx()]
    assert len(names) == len(set(names))


def test_every_sound_effect_has_a_known_real_level():
    assert {item["real"] for item in all_sfx()} <= REAL_LEVELS


def test_sfx_group_rows_fit_two_columns():
    for g in sfx.CONTENT["groups"]:
        assert g["rows"] * 2 >= len(g["items"]) > (g["rows"] - 1) * 2


def test_sfx_group_tip_is_a_dict_or_none():
    assert sfx.group("t", "j", [], tip=("H", "T"))["tip"] == {"heading": "H", "text": "T"}
    assert sfx.group("t", "j", [])["tip"] is None


def test_sfx_quiz_has_an_answer_per_word():
    quiz = sfx.CONTENT["quiz"]
    assert len(quiz["words"]) == len(quiz["scenes"]) == quiz["answers"].count("-")


def test_there_are_exactly_100_words():
    assert len(all_words()) == 100


def test_words_are_unique_and_not_glue():
    names = [item["word"] for item in all_words()]
    glue = {item["word"] for item in words.GLUE}
    assert len(names) == len(set(names)) and not glue & set(names)


def test_there_are_20_glue_words():
    assert len(words.GLUE) == 20


def test_words_in_each_group_are_sorted_by_rank():
    for g in words.GROUPS:
        ranks = [item["rank"] for item in g["items"]]
        assert ranks == sorted(ranks), g["title"]


def test_pages_cover_every_group_once():
    paged = [g["title"] for pg in words.CONTENT["pages"] for g in pg["groups"]]
    assert sorted(paged) == sorted(g["title"] for g in words.GROUPS)


@pytest.mark.parametrize("rank, expected", [(1, 0.0), (10, 33.3), (100, 66.7), (1000, 100.0)])
def test_log_position(rank, expected):
    assert words.log_position(rank) == expected


def test_flavour_ranks_higher_in_manga():
    for f in words.MANGA_FLAVOUR:
        assert f["manga"] < f["all"] and f["manga_pos"] < f["all_pos"]


def test_page_defaults_to_no_lines():
    assert words.page(["g"]) == {"groups": ["g"], "lines": []}


@pytest.mark.parametrize("rows", ["i_words", "you_words", "name_endings", "endings"])
def test_role_verdicts_are_valid(rows):
    assert {r["verdict"] for r in role.CONTENT[rows]} <= VERDICTS


def test_every_risky_word_says_why():
    assert all(r["why"] for r in role.CONTENT["risky"])


def test_role_quiz_has_an_answer_per_line():
    quiz = role.CONTENT["quiz"]
    assert len(quiz["lines"]) == len(quiz["speakers"]) == quiz["answers"].count("-")


def test_no_guide_promises_a_plan_from_the_trial():
    """A 15-minute trial checks the fit; it doesn't hand over a plan (same rule as the website)."""
    from magnets.guides import GUIDES
    for guide in GUIDES:
        items = guide.content["cta"]["items"]
        assert "See if we're a good fit" in items
        assert not any("plan" in item.lower() for item in items), guide.slug
