"""The guide pages and guide cards show a picture of each PDF's cover."""

import pytest

from leads.guides import find_guide

pytestmark = pytest.mark.django_db
SLUG = "manga-sound-effects"


def cover_tag(slug: str) -> str:
    return f'src="/static/{find_guide(slug).cover}"'


def test_guide_page_shows_its_cover(client):
    page = client.get(f"/free/{SLUG}/").content.decode()
    assert f'class="cover-img guide-cover" {cover_tag(SLUG)}' in page


def test_guide_page_lists_the_other_guides_with_their_covers(client):
    page = client.get(f"/free/{SLUG}/").content.decode()
    assert f'class="cover-img small" {cover_tag("learn-hiragana")}' in page


def test_home_page_guide_cards_show_covers(client):
    page = client.get("/").content.decode()
    assert cover_tag(SLUG) in page and "cover-card" not in page
