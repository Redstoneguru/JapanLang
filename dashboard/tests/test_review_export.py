"""The reviews CSV can't carry spreadsheet formulas."""

import pytest

from dashboard.review_export import spreadsheet_safe


@pytest.mark.parametrize("text, safe", [
    ("=HYPERLINK(\"x\")", "'=HYPERLINK(\"x\")"), ("+1", "'+1"), ("-cmd", "'-cmd"), ("@sum", "'@sum"),
    ("猫", "猫"), ("", ""), (None, ""),
])
def test_spreadsheet_safe(text, safe):
    assert spreadsheet_safe(text) == safe
