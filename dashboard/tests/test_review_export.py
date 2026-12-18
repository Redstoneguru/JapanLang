"""The reviews CSV can't carry spreadsheet formulas."""

import pytest

from accounts.models import User
from dashboard.review_export import spreadsheet_safe


@pytest.mark.parametrize("text, safe", [
    ("=HYPERLINK(\"x\")", "'=HYPERLINK(\"x\")"), ("+1", "'+1"), ("-cmd", "'-cmd"), ("@sum", "'@sum"),
    ("猫", "猫"), ("", ""), (None, ""),
])
def test_spreadsheet_safe(text, safe):
    assert spreadsheet_safe(text) == safe


@pytest.mark.django_db
def test_a_japanese_username_gives_a_valid_download_name(client):
    tutor = User.objects.create_user("sensei", role=User.Role.TUTOR)
    learner = User.objects.create_user("ゆき", role=User.Role.STUDENT)
    client.force_login(tutor)
    header = client.get(f"/students/{learner.pk}/reviews.csv")["Content-Disposition"]
    assert header.startswith("attachment; filename*=utf-8''reviews-%E3%82%86%E3%81%8D-")
    header.encode("latin-1")  # HTTP headers must be latin-1: the raw name would break it
