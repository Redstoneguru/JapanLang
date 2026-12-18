"""The trial booking page says the right thing to whoever is reading it: "No account needed"
only to visitors, and a log-in link with the error for a student's email.

The clock is fixed at Monday 1 March 2027, 09:00 in Los Angeles; open hours are
Monday–Friday 16:00–20:00.
"""

from datetime import datetime, time
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.core.cache import cache
from django.urls import reverse

from accounts.models import User
from scheduling.models import Lesson, WeeklyAvailability
from scheduling.trials import STUDENT_EMAIL

pytestmark = pytest.mark.django_db
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=ZoneInfo("America/Los_Angeles"))
TRIAL = {"start": "2027-03-02T16:00:00-08:00", "name": "Kai", "email": "kai@example.com",
         "time_zone": "America/Los_Angeles", "website": ""}
LOGIN_TO_BOOK = f'href="{reverse("login")}?next={reverse("book_lesson")}"'


@pytest.fixture(autouse=True)
def fixed_clock(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    cache.clear()
    for weekday in range(5):
        WeeklyAvailability.objects.create(weekday=weekday, start_time=time(16), end_time=time(20))
    with patch("django.utils.timezone.now", return_value=NOW):
        yield


def page(client) -> str:
    return client.get("/book/").content.decode()


def test_visitors_read_no_account_needed(client):
    assert "No account needed" in page(client)


def test_logged_in_learners_dont(client):
    client.force_login(User.objects.create_user("mia", email="mia@example.com", password="pw", role=User.Role.LEARNER))
    assert "No account needed" not in page(client)


def test_a_students_email_gets_a_log_in_link_by_email(client, mailoutbox):
    """The page looks like any booking, so it doesn't reveal who's a student (F30)."""
    User.objects.create_user("kai", email="kai@example.com", password="pw", role=User.Role.STUDENT)
    html = client.post("/book/", TRIAL, follow=True).content.decode()
    assert STUDENT_EMAIL not in html and LOGIN_TO_BOOK not in html
    assert STUDENT_EMAIL in mailoutbox[0].body and reverse("login") in mailoutbox[0].body


def test_other_errors_get_no_log_in_link(client):
    html = client.post("/book/", TRIAL | {"start": "2027-03-02T03:00:00-08:00"}).content.decode()
    assert 'class="errorlist"' in html and LOGIN_TO_BOOK not in html


def test_the_page_without_errors_has_no_log_in_link(client):
    assert LOGIN_TO_BOOK not in page(client)
