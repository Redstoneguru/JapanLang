"""Every email the site sends is branded: an HTML part with the JapanLang look, and matching plain text."""

from unittest.mock import MagicMock

import pytest
from django.contrib.auth import get_user_model
from django.core.mail import EmailMessage
from django.test import Client
from django.urls import reverse

from accounts.password_reset import reset_url
from config.branded_email import html_part
from scheduling.email_preview import FOLLOW_UPS, PreviewMailer, all_previews, sample_trial
from scheduling.emails import greeting_name, lesson_noun
from scheduling.models import Lesson
from scheduling.templatetags.email_parts import html_version

pytestmark = pytest.mark.django_db


def every_message():
    """Every branded email: the follow-ups use a plain layout on purpose and have their own tests."""
    groups = {name: previews for name, previews in all_previews().items() if name != FOLLOW_UPS}
    return [m for previews in groups.values() for p in previews for m in p.messages]


def test_every_email_has_a_branded_html_part():
    messages = every_message()
    assert len(messages) >= 20
    for msg in messages:
        html = html_part(msg)
        assert "日本語" in html and "#c2410c" in html, msg.subject
        assert "receiving this email" in html or "automatic notification" in html, msg.subject


def test_every_plain_text_part_ends_with_the_footer():
    for msg in every_message():
        assert "One-to-one Japanese lessons, free flashcards and guides" in msg.body, msg.subject
        assert "{%" not in msg.body and "{{" not in msg.body, msg.subject


def test_attendees_are_greeted_by_first_name():
    msg = PreviewMailer(sample_trial()).to_attendee("booked")
    assert "Hi Mia," in msg.body and "Hi Mia," in html_part(msg)


@pytest.mark.parametrize("name, expected", [("Mia Tanaka", "Mia"), ("  aiko ", "aiko"), ("", "there")])
def test_greeting_name(name, expected):
    assert greeting_name(MagicMock(attendee_name=name)) == expected


def test_lesson_noun():
    assert lesson_noun(Lesson(kind=Lesson.Kind.TRIAL)) == "free trial lesson"
    assert lesson_noun(Lesson(kind=Lesson.Kind.LESSON)) == "Japanese lesson"


def test_what_people_wrote_is_escaped_in_the_html():
    trial = sample_trial()
    trial.prospect.goals = "<script>alert(1)</script>"
    msg = PreviewMailer(trial).to_tutor("booked")
    assert "<script>" not in html_part(msg) and "&lt;script&gt;" in html_part(msg)
    assert "<script>alert(1)</script>" in msg.body  # plain text is shown as written


def test_cancelled_email_has_no_join_link_but_a_rebook_button():
    msg = PreviewMailer(sample_trial()).to_attendee("cancelled")
    html = html_part(msg)
    assert "meet.example.com" not in html and "Book another time" in html and reverse("trial_book") in html


def test_one_hour_reminder_leads_with_a_join_button():
    html = html_part(PreviewMailer(sample_trial()).to_attendee("soon"))
    assert "Join the lesson" in html and "meet.example.com" in html


def test_reset_url_is_the_full_link_on_site_url(settings):
    settings.SITE_URL = "https://japanlang.com"
    context = {"protocol": "http", "domain": "evil.example", "uid": "MQ", "token": "abc-123"}
    assert reset_url(context) == "https://japanlang.com" + reverse("password_reset_confirm", args=["MQ", "abc-123"])


def test_html_version_filter():
    assert html_version(EmailMessage("S", "plain")) == ""
    assert "日本語" in html_version(PreviewMailer(sample_trial()).to_attendee("booked"))


def test_preview_page_shows_the_html_and_the_plain_text():
    tutor = get_user_model().objects.create_user("sensei", "sensei@example.com", "pw", role="tutor")
    client = Client()
    client.force_login(tutor)
    page = client.get(reverse("email_previews")).content.decode()
    assert 'class="email-html" sandbox srcdoc=' in page and "Plain-text version" in page


def test_preview_html_is_escaped_so_the_whole_email_shows():
    tutor = get_user_model().objects.create_user("sensei", "sensei@example.com", "pw", role="tutor")
    client = Client()
    client.force_login(tutor)
    page = client.get(reverse("email_previews")).content.decode()
    assert 'srcdoc="&lt;!DOCTYPE html&gt;' in page and 'srcdoc="<!DOCTYPE' not in page


def test_the_lesson_time_is_as_big_and_bold_as_the_date():
    html = html_part(PreviewMailer(sample_trial()).to_attendee("booked"))
    date, time = [part.split("</b>")[0] for part in html.split('class="lesson-when" style="font-size:18px;">')[1:3]]
    assert any(day in date for day in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"))
    assert time.endswith(("AM", "PM")) and "–" in time


def test_lesson_details_text_is_never_smaller_than_the_body():
    html = html_part(PreviewMailer(sample_trial()).to_tutor("booked"))
    assert "font-size:15px" not in html
