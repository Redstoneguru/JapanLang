"""Zone names in a sentence: "Tokyo time", but never "Pacific Time (US & Canada) time"."""

import pytest
from django.template import Context, Template

from accounts.models import User
from scheduling.zones import zone_time

pytestmark = pytest.mark.django_db


def test_a_name_with_time_in_it_is_kept_as_it_is():
    assert zone_time("America/Los_Angeles") == "Pacific Time (US & Canada)"


def test_a_city_gets_time_after_it():
    assert zone_time("Asia/Tokyo") == "Tokyo time"


def test_another_spelling_reads_the_same():
    assert zone_time("Asia/Calcutta") == zone_time("Asia/Kolkata")


def test_the_filter_reads_the_same_and_skips_blanks():
    template = Template("{% load zone_names %}[{{ a|zone_time }}][{{ b|zone_time }}]")
    assert template.render(Context({"a": "America/New_York", "b": ""})) == "[Eastern Time (US &amp; Canada)][]"


def test_tutor_pages_never_say_time_twice(client):
    tutor = User.objects.create_user("sensei", email="t@example.com", password="pw", role=User.Role.TUTOR)
    student = User.objects.create_user("kai", email="k@example.com", password="pw", role=User.Role.STUDENT,
                                       time_zone="America/Los_Angeles")
    client.force_login(tutor)
    page = client.get(f"/students/{student.pk}/").content.decode()
    assert "Pacific Time (US &amp; Canada)" in page and "Canada) time" not in page
