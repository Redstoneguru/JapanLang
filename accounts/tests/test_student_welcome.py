"""The email a learner gets when the tutor presses "Make them a student" (accounts/student_welcome.py).
Students who join through a sign-up link are told on screen instead, so they get no email."""

from datetime import timedelta
from unittest.mock import patch

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.student_accounts import join_if_invited
from accounts.student_welcome import SUBJECT, TAG, student_welcome_email
from scheduling.models import Lesson, Prospect

from .conftest import client_for

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def confirmed(learner):
    learner.confirm_email()


def welcomes(mailoutbox):
    return [m for m in mailoutbox if m.subject == SUBJECT]


def test_the_button_on_their_page_emails_them(tutor, learner, mailoutbox):
    client_for(tutor).post(reverse("make_learner_a_student", args=[learner.pk]))
    sent = welcomes(mailoutbox)
    assert len(sent) == 1 and sent[0].to == ["mia@example.com"]


def test_the_button_on_a_trials_page_emails_them(tutor, learner, mailoutbox):
    prospect = Prospect.objects.create(name="Mia", email="mia@example.com")
    start = timezone.now() - timedelta(days=1)  # a trial they had: the prospect's page lists them
    Lesson.objects.create(start=start, end=start + timedelta(minutes=15), kind=Lesson.Kind.TRIAL, prospect=prospect)
    response = client_for(tutor).post(reverse("prospect_make_student", args=[prospect.pk]))
    learner.refresh_from_db()
    assert response.status_code == 302 and not learner.is_learner and len(welcomes(mailoutbox)) == 1


def test_an_unconfirmed_learner_stays_a_learner_and_gets_nothing(tutor, learner, mailoutbox):
    type(learner).objects.filter(pk=learner.pk).update(email_confirmed_at=None)
    client_for(tutor).post(reverse("make_learner_a_student", args=[learner.pk]))
    assert welcomes(mailoutbox) == []


def test_joining_through_a_sign_up_link_sends_no_email(learner, mailoutbox):
    Prospect.objects.create(name="Mia", email="mia@example.com", signup_link_sent_at="2027-01-01T00:00Z")
    assert join_if_invited(learner) and welcomes(mailoutbox) == []


def test_the_email_says_what_changed_and_links_to_lessons(learner):
    msg = student_welcome_email(learner)
    html = msg.alternatives[0][0]
    assert "student account" in msg.body and reverse("my_lessons") in msg.body
    assert "See or book your lessons" in html and "Hi Mia" in msg.body


def test_the_email_is_tagged(learner):
    assert student_welcome_email(learner).tags == [TAG]


def test_a_sending_failure_still_makes_them_a_student(tutor, learner, caplog):
    with patch("django.core.mail.EmailMultiAlternatives.send", side_effect=OSError("down")):
        client_for(tutor).post(reverse("make_learner_a_student", args=[learner.pk]))
    learner.refresh_from_db()
    assert not learner.is_learner and "Couldn't send the student welcome email" in caplog.text


def test_the_email_preview_page_shows_it(tutor):
    page = client_for(tutor).get(reverse("email_previews")).content.decode()
    assert "Now a student" in page
