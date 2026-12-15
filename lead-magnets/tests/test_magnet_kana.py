"""Checks on the hiragana guide's content: all 46, the days cover them once, romaji rules."""

from magnets.content import kana


def all_kana():
    return [k for r in kana.CHART for k in r["items"]]


def test_there_are_exactly_46_unique_hiragana():
    chars = [k["char"] for k in all_kana()]
    assert len(chars) == 46 == len(set(chars))


def test_every_kana_has_romaji_and_a_trick():
    assert all(k["romaji"] and len(k["trick"]) > 10 for k in all_kana())


def test_days_1_to_4_plus_the_last_row_cover_the_chart_once():
    taught = [k["char"] for d in kana.DAYS for r in d["rows"] for k in r["items"]]
    taught += [k["char"] for k in kana.W_ROW["items"]]
    assert sorted(taught) == sorted(k["char"] for k in all_kana())


def test_day_counts_match_their_rows():
    assert [d["count"] for d in kana.DAYS] == [10, 10, 10, 13]


def test_chart_grid_is_five_wide_with_gaps_only_in_y_and_w():
    grid = kana.CHART_GRID
    assert all(len(r["cells"]) == 5 for r in grid)
    gaps = {r["name"]: [i for i, c in enumerate(r["cells"]) if c is None] for r in grid}
    assert gaps["Y"] == [1, 3] and gaps["W"] == [1, 2, 3] and grid[-1]["cells"][0]["char"] == "ん"
    assert sum(c is not None for r in grid for c in r["cells"]) == 46


def test_25_voiced_sounds():
    assert sum(len(v["sounds"]) for v in kana.DAKUTEN) == 25


def test_combination_romaji():
    cells = {c["char"]: c["romaji"] for row in kana.COMBOS for c in row["cells"]}
    assert len(cells) == 33
    assert (cells["きゃ"], cells["しゅ"], cells["ちょ"], cells["じゃ"]) == ("kya", "shu", "cho", "ja")


def test_practice_answers_are_numbered_in_order():
    block = kana.practice("t", [("ねこ", "neko", "cat"), ("いぬ", "inu", "dog")])
    assert block["answers"] == "1. neko · 2. inu" and block["words"][1] == {"jp": "いぬ", "en": "dog"}


def test_reading_test_has_15_words_with_answers():
    assert len(kana.QUIZ["words"]) == 15 and kana.QUIZ["answers"].startswith("1. ai") and "15. arigatou" in kana.QUIZ["answers"]
