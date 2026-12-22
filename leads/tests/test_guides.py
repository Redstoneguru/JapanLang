import pytest
from django.conf import settings
from django.http import Http404

from leads.guides import GUIDES, find_guide


def test_find_guide_by_slug():
    assert find_guide("manga-sound-effects").title == "Manga Sound Effects Decoded"


def test_unknown_guide_is_a_404():
    with pytest.raises(Http404):
        find_guide("nope")


def test_slugs_are_unique():
    slugs = [g.slug for g in GUIDES]
    assert len(slugs) == len(set(slugs))


def test_every_guide_has_a_built_pdf():
    """Catches a guide added here but not built by lead-magnets/build.py (or a renamed slug)."""
    for guide in GUIDES:
        assert guide.pdf_path.exists(), f"Missing {guide.pdf_path}: run python3 lead-magnets/build.py"


def test_pdf_path_follows_the_setting(tmp_path, settings):
    settings.LEAD_MAGNET_PDF_DIR = tmp_path
    assert GUIDES[0].pdf_path == tmp_path / f"{GUIDES[0].slug}.pdf"


def test_every_guide_has_a_cover_picture():
    """The guide pages show static/<cover>, saved by lead-magnets/build.py."""
    for guide in GUIDES:
        cover = settings.BASE_DIR / "static" / guide.cover
        assert cover.exists(), f"Missing {cover}: run python3 lead-magnets/build.py"


def test_cover_is_named_after_the_slug():
    assert find_guide("learn-hiragana").cover == "img/guides/learn-hiragana.jpg"


def test_every_guide_has_three_short_points():
    """They sit just above the email box, so they stay short enough for one line each."""
    for guide in GUIDES:
        assert len(guide.inside) == 3 and all(len(point) <= 52 for point in guide.inside), guide.slug


def test_no_trial_step_promises_a_plan_from_the_short_free_call():
    assert not [step for guide in GUIDES for step in guide.trial_items if "plan" in step.lower()]
