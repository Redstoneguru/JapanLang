"""A trial link that no longer works says why as best we know: replaced (the booking's email
was changed, so it has a new link), too old, or mistyped. Never a bare 404.

The clock is fixed at Monday 1 March 2027, 09:00 in Los Angeles; open hours are
Monday–Friday 16:00–20:00.
"""

from datetime import datetime, time, timedelta
from unittest.mock import patch
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import pytest
from django.core.cache import cache

from scheduling.models import Lesson, WeeklyAvailability
from scheduling.trials import EXPIRED, MISTYPED, REPLACED, confirm_url, dead_code_reason

pytestmark = pytest.mark.django_db
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=ZoneInfo("America/Los_Angeles"))
TRIAL = {"start": "2027-03-02T16:00:00-08:00", "name": "Mia", "email": "mia@gmial.com",
         "time_zone": "America/Los_Angeles", "website": ""}
NEW_LINK = "we sent a new link to the new address"


@pytest.fixture(autouse=True)
def fixed_clock(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    cache.clear()
    for weekday in range(5):
        WeeklyAvailability.objects.create(weekday=weekday, start_time=time(16), end_time=time(20))
    with patch("django.utils.timezone.now", return_value=NOW):
        yield


def confirm_path(message) -> str:
    return urlsplit(next(l for l in message.body.splitlines() if "/book/confirm/" in l).strip()).path


def book_then_fix_email(client):
    """Booked with a typo, then moved to the right address: the first email's links are dead."""
    client.post("/book/", TRIAL)
    old = Lesson.objects.get()
    old_token = old.manage_token
    client.post(f"/book/{old_token}/email/", {"email": "mia@gmail.com"})
    return old_token


def code(path: str) -> str:
    return path.rstrip("/").rsplit("/", 1)[-1]


def test_an_old_confirm_link_says_it_was_replaced(client, mailoutbox):
    book_then_fix_email(client)
    response = client.get(confirm_path(mailoutbox[0]))
    page = response.content.decode()
    assert response.status_code == 404 and NEW_LINK in page and "mistyped" not in page


def test_an_old_manage_link_gets_a_page_not_a_bare_404(client, mailoutbox):
    old_token = book_then_fix_email(client)
    response = client.get(f"/book/{old_token}/")
    assert response.status_code == 404 and NEW_LINK in response.content.decode()
    assert "This link no longer works" in response.content.decode()


def test_a_too_old_confirm_link_says_so(client, mailoutbox):
    client.post("/book/", TRIAL)
    path = confirm_path(mailoutbox[0])
    with patch("django.utils.timezone.now", return_value=NOW + timedelta(days=3)), \
         patch("time.time", return_value=(NOW + timedelta(days=3)).timestamp()):
        page = client.get(path).content.decode()
    assert "Confirmation links work for 2 days" in page and NEW_LINK not in page


def test_a_mistyped_confirm_link_says_so(client):
    page = client.get("/book/confirm/not-a-real-code/").content.decode()
    assert "It may be mistyped" in page and NEW_LINK not in page


def test_the_reasons(client, mailoutbox):
    client.post("/book/", TRIAL)
    good = code(confirm_path(mailoutbox[0]))
    assert dead_code_reason(good) == REPLACED  # genuine and fresh (callers only ask when no trial matches)
    assert dead_code_reason(good + "x") == MISTYPED
    with patch("time.time", return_value=(NOW + timedelta(days=3)).timestamp()):
        assert dead_code_reason(good) == EXPIRED


def test_a_working_link_still_works(client, mailoutbox):
    client.post("/book/", TRIAL)
    lesson = Lesson.objects.get()
    assert client.get(urlsplit(confirm_url(lesson)).path).status_code == 200
    assert client.get(f"/book/{lesson.manage_token}/").status_code == 200
