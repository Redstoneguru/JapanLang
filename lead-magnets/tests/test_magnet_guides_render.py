"""Guide lookup and HTML rendering."""

import pytest
from django.utils.html import escape

from magnets.brand import BRAND
from magnets.guides import GUIDES, find
from magnets.render import render
from magnets.content import kana, role, sfx, words


@pytest.fixture(scope="module")
def html():
    return {g.slug: render(g) for g in GUIDES}


def test_find_returns_the_guide():
    assert find("manga-sound-effects").template == "sfx.html"


def test_find_unknown_slug_raises():
    with pytest.raises(KeyError):
        find("no-such-guide")


def test_slugs_are_unique():
    slugs = [g.slug for g in GUIDES]
    assert len(slugs) == len(set(slugs)) == 4


def test_context_has_brand_title_and_content():
    ctx = find("top-100-manga-words").context()
    assert ctx["brand"] == BRAND and ctx["title"] and "glue" in ctx


def test_each_guide_renders_ten_pages(html):
    for slug, page in html.items():
        assert page.count('<section class="page') == 10, slug


def test_sfx_page_contains_every_sound_effect(html):
    for g in sfx.CONTENT["groups"]:
        for item in g["items"]:
            assert item["word"] in html["manga-sound-effects"]


def test_words_page_contains_every_word(html):
    for item in [i for g in words.GROUPS for i in g["items"]] + words.GLUE:
        assert item["word"] in html["top-100-manga-words"]


def test_role_page_contains_every_row(html):
    for key in ("i_words", "you_words", "name_endings"):
        for r in role.CONTENT[key]:
            assert r["word"] in html["manga-vs-real-japanese"]


def test_cta_links_to_the_sites_whats_next_page(html):
    for slug, page in html.items():
        assert f'href="https://{BRAND["site"]}/free/{slug}/next"' in page


def test_hiragana_guide_shows_every_kana_and_its_trick(html):
    page = html["learn-hiragana"]
    for r in kana.CHART:
        for k in r["items"]:
            assert k["char"] in page and escape(k["trick"]) in page
