"""The confirmation email goes through the limits on emails strangers can make us send."""

from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import pytest
from django.core.cache import cache

from deliverability.models import EmailProblem
from scheduling.confirmation_email import ConfirmationEmail
from scheduling.models import Lesson, Prospect

pytestmark = pytest.mark.django_db
START = datetime(2030, 3, 4, 16, 0, tzinfo=ZoneInfo("America/Los_Angeles"))


def pending(email="mia@example.com") -> Lesson:
    prospect = Prospect.objects.create(name="Mia", email=email)
    return Lesson.objects.create(start=START, end=START + timedelta(minutes=15), kind=Lesson.Kind.TRIAL,
                                 prospect=prospect, status=Lesson.Status.PENDING, hold_until=START)


def minute_passes(lesson):
    cache.delete(ConfirmationEmail(lesson)._recent_key())


def test_it_sends_and_says_so(mailoutbox):
    assert ConfirmationEmail(pending()).send() == ConfirmationEmail.SENT
    assert [m.to for m in mailoutbox] == [["mia@example.com"]]


def test_it_skips_an_address_that_bounced_and_says_so(mailoutbox):
    EmailProblem.objects.create(email="mia@example.com", kind=EmailProblem.Kind.BOUNCED, occurred_at=START)
    assert ConfirmationEmail(pending()).send() == ConfirmationEmail.BLOCKED and mailoutbox == []


def test_it_never_tells_the_tutor(mailoutbox, django_user_model):
    django_user_model.objects.create_user("sensei", email="sensei@example.com", password="pw", role="tutor")
    ConfirmationEmail(pending()).send()
    assert all(m.to != ["sensei@example.com"] for m in mailoutbox)


def test_a_second_send_within_a_minute_waits(mailoutbox):
    lesson = pending()
    ConfirmationEmail(lesson).send()
    assert ConfirmationEmail(lesson).send() == ConfirmationEmail.TOO_SOON and len(mailoutbox) == 1


def test_waiting_does_not_use_up_the_daily_limit(mailoutbox):
    lesson = pending()
    for _ in range(20):
        ConfirmationEmail(lesson).send()
    minute_passes(lesson)
    assert ConfirmationEmail(lesson).send() == ConfirmationEmail.SENT


def test_the_sixth_email_in_a_day_is_too_many(mailoutbox):
    lesson = pending()
    results = []
    for _ in range(6):
        results.append(ConfirmationEmail(lesson).send())
        minute_passes(lesson)
    assert results == [ConfirmationEmail.SENT] * 5 + [ConfirmationEmail.TOO_MANY] and len(mailoutbox) == 5


def test_a_new_address_for_the_same_booking_need_not_wait(mailoutbox):
    lesson = pending()
    ConfirmationEmail(lesson).send()
    lesson.prospect.email = "fixed@example.com"
    assert ConfirmationEmail(lesson).send() == ConfirmationEmail.SENT
