"""A browser that booked a free trial sees "You're booked" on the public pages, with a link back."""

from datetime import timedelta

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from scheduling.models import Lesson, Prospect
from scheduling.remembered_trial import COOKIE, still_ahead

pytestmark = pytest.mark.django_db
NOW = timezone.now()


def trial(days=2, status=Lesson.Status.SCHEDULED, hold_minutes=30):
    start = NOW + timedelta(days=days)
    prospect = Prospect.objects.create(name="Mia", email="mia@example.com")
    return Lesson.objects.create(start=start, end=start + timedelta(minutes=15), kind=Lesson.Kind.TRIAL,
                                 status=status, prospect=prospect, hold_until=NOW + timedelta(minutes=hold_minutes))


def visited(lesson) -> Client:
    """A browser that has opened this trial's private page."""
    c = Client()
    c.get(reverse("trial_manage", args=[lesson.manage_token]))
    return c


def manage_link(lesson):
    return reverse("trial_manage", args=[lesson.manage_token])


def test_opening_the_trial_page_remembers_it():
    lesson = trial()
    c = visited(lesson)
    assert COOKIE in c.cookies and c.cookies[COOKIE]["httponly"]
    page = c.get("/").content.decode()
    assert "You're booked for a free trial" in page and manage_link(lesson) in page


@pytest.mark.parametrize("url", ["/", "/book/"])
def test_the_bar_shows_on_the_home_and_booking_pages(url):
    lesson = trial()
    assert manage_link(lesson) in visited(lesson).get(url).content.decode()


def test_an_unconfirmed_trial_asks_them_to_confirm():
    lesson = trial(status=Lesson.Status.PENDING)
    page = visited(lesson).get("/").content.decode()
    assert "Confirm your email to keep your free trial" in page and manage_link(lesson) in page


def test_an_unconfirmed_trial_offers_to_resend_the_email():
    lesson = trial(status=Lesson.Status.PENDING)
    page = visited(lesson).get("/").content.decode()
    assert f'action="{reverse("trial_resend", args=[lesson.manage_token])}"' in page and "Resend email" in page


def test_a_confirmed_trial_has_no_resend_button():
    lesson = trial()
    assert "Resend email" not in visited(lesson).get("/").content.decode()


def test_other_browsers_see_nothing():
    trial()
    assert "You're booked" not in Client().get("/").content.decode()


def test_a_cancelled_trial_is_forgotten():
    lesson = trial()
    c = visited(lesson)
    Lesson.objects.filter(pk=lesson.pk).update(status=Lesson.Status.CANCELLED)
    assert "You're booked" not in c.get("/").content.decode()


def test_a_tampered_cookie_is_ignored():
    trial()
    c = Client()
    c.cookies[COOKIE] = "not-a-real-token"
    assert c.get("/").status_code == 200 and "You're booked" not in c.get("/").content.decode()


def test_only_trials_still_ahead_count():
    assert still_ahead(trial(days=1), NOW)
    assert not still_ahead(trial(days=-1), NOW)
    assert still_ahead(trial(status=Lesson.Status.PENDING), NOW)
    assert not still_ahead(trial(status=Lesson.Status.PENDING, hold_minutes=-3 * 24 * 60), NOW)


# ---------- F32: shared computers ----------
def test_the_cookie_expires_when_the_trial_ends():
    lesson = trial(days=2)
    max_age = int(visited(lesson).cookies[COOKIE]["max-age"])
    assert abs(max_age - (lesson.end - timezone.now()).total_seconds()) < 60


def test_someone_else_signing_in_on_that_browser_does_not_see_it(django_user_model):
    lesson = trial()
    c = visited(lesson)
    c.force_login(django_user_model.objects.create_user("ben", email="ben@example.com", password="pw",
                                                       role="learner"))
    assert manage_link(lesson) not in c.get(reverse("trial_book")).content.decode()


def test_its_owner_signing_in_still_sees_it(django_user_model):
    lesson = trial()
    c = visited(lesson)
    c.force_login(django_user_model.objects.create_user("mia", email="Mia@example.com", password="pw", role="learner"))
    assert manage_link(lesson) in c.get(reverse("trial_book"), follow=True).content.decode()
