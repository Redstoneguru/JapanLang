"""iPhones zoom in on text boxes under 16px, so on touch screens none are."""

from django.conf import settings

CSS = (settings.BASE_DIR / "static" / "css" / "app.css").read_text()
TOUCH_RULE = "@media (pointer: coarse) {\n  input[type=text]"


def test_touch_screens_get_16px_text_boxes():
    block = CSS[CSS.index(TOUCH_RULE):]
    block = block[:block.index("}")]
    for kind in ("text", "password", "email", "number", "url", "tel", "search", "date", "time"):
        assert f"input[type={kind}]" in block
    assert "select" in block and "textarea" in block and "font-size: 1rem" in block


def test_touch_rule_comes_after_every_base_text_box_rule():
    """A later base rule (font-size: .96rem) would quietly win again."""
    assert CSS.rindex("font-size: .96rem") < CSS.index(TOUCH_RULE)
