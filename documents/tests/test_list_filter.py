"""The notes list ignores a student filter that isn't a number instead of failing."""

import pytest

from accounts.models import User

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("value", ["abc", "1 OR 1=1", "-1", ""])
def test_a_bad_student_filter_shows_every_note(client, value):
    client.force_login(User.objects.create_user("sensei", role=User.Role.TUTOR))
    response = client.get("/docs/", {"student": value})
    assert response.status_code == 200 and response.context["student_id"] == ""
