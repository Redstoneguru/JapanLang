"""On a shared computer, the next person shouldn't see the last person's free trial: logging
out forgets it, and the sign-up form never fills in an email that already has an account."""

from datetime import timedelta

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from scheduling.models import Lesson, Prospect
from scheduling.remembered_trial import COOKIE

from .conftest import client_for

pytestmark = pytest.mark.django_db
BOOKED_BAR = "You're booked for a free trial"


def trial(email="mia@example.com", name="Mia Rossi") -> Lesson:
    start = timezone.now() + timedelta(days=3)
    prospect = Prospect.objects.create(name=name, email=email)
    return Lesson.objects.create(start=start, end=start + timedelta(minutes=15), kind=Lesson.Kind.TRIAL,
                                 status=Lesson.Status.SCHEDULED, prospect=prospect)


def opened(client: Client, lesson: Lesson) -> Client:
    client.get(reverse("trial_manage", args=[lesson.manage_token]))
    return client


def test_logging_out_deletes_the_trial_cookie(learner):
    c = opened(client_for(learner), trial())
    response = c.post(reverse("logout"))
    assert response.cookies[COOKIE].value == "" and response.cookies[COOKIE]["max-age"] == 0


def test_after_logging_out_the_home_page_no_longer_shows_the_trial(learner):
    c = opened(client_for(learner), trial())
    assert BOOKED_BAR in c.get("/book/").content.decode()
    c.post(reverse("logout"))
    assert BOOKED_BAR not in c.get("/book/").content.decode()


def test_logging_out_still_logs_out(learner):
    c = opened(client_for(learner), trial())
    c.post(reverse("logout"))
    assert "_auth_user_id" not in c.session


def test_sign_up_is_not_filled_in_with_an_email_that_has_an_account(learner):
    c = opened(Client(), trial(email="MIA@example.com"))
    page = c.get(reverse("signup")).content.decode()
    assert "mia@example.com" not in page.lower()


def test_sign_up_is_still_filled_in_for_a_visitor_without_an_account(db):
    c = opened(Client(), trial(email="new@example.com", name="Noa Lee"))
    page = c.get(reverse("signup")).content.decode()
    assert "new@example.com" in page and 'value="Noa"' in page
