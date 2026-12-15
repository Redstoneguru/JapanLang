"""Where replies go: REPLY_TO_EMAIL if it's set, otherwise the tutor's own address."""

from datetime import timedelta

import pytest
from django.utils import timezone

from accounts.models import User
from scheduling.email_preview import PLACEHOLDER_TUTOR, PreviewMailer
from scheduling.emails import LessonMailer, reply_to_addresses
from scheduling.models import Lesson, Prospect

pytestmark = pytest.mark.django_db
INBOX = "justin@japanlang.com"


@pytest.fixture
def tutor():
    return User.objects.create_user("sensei", password="pw-12345-x", role="tutor", email="sensei@example.com")


@pytest.fixture
def trial():
    prospect = Prospect.objects.create(name="Mia", email="mia@example.com")
    start = timezone.now() + timedelta(days=2)
    return Lesson.objects.create(kind=Lesson.Kind.TRIAL, prospect=prospect, start=start,
                                 end=start + timedelta(minutes=15), status=Lesson.Status.SCHEDULED)


def test_unset_means_the_tutors_own_address(tutor, settings):
    settings.REPLY_TO_EMAIL = ""
    assert reply_to_addresses() == ["sensei@example.com"]


def test_the_setting_wins_over_the_tutors_address(tutor, settings):
    settings.REPLY_TO_EMAIL = INBOX
    assert reply_to_addresses() == [INBOX]


def test_lesson_emails_reply_to_the_setting_but_still_notify_the_tutor(tutor, trial, settings):
    settings.REPLY_TO_EMAIL = INBOX
    to_mia, to_tutor = LessonMailer(trial).build_all("booked")
    assert to_mia.reply_to == [INBOX] and to_tutor.to == ["sensei@example.com"] and to_tutor.reply_to == []


def test_previews_fall_back_to_a_placeholder_without_a_tutor(trial, settings):
    settings.REPLY_TO_EMAIL = ""
    assert PreviewMailer(trial).to_attendee("booked").reply_to == [PLACEHOLDER_TUTOR]
