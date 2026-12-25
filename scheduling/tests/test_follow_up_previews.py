"""The follow-up emails' section of the email previews page: every email, every version, nothing saved."""

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse

from config.branded_email import html_part
from leads.models import FollowUp, Lead
from scheduling.email_preview import FOLLOW_UPS, all_previews
from scheduling.follow_up_previews import follow_up_previews

pytestmark = pytest.mark.django_db


def test_one_preview_per_day_in_order():
    assert [p.title for p in follow_up_previews()] == ["Day 1", "Day 3", "Day 5", "Day 7", "Day 10", "Day 14"]


def test_day_one_shows_every_guides_version():
    subjects = [m.subject for m in follow_up_previews()[0].messages]
    assert len(subjects) == 4 and len(set(subjects)) == 4


def test_day_five_shows_the_new_and_learner_versions():
    bodies = [m.body for m in follow_up_previews()[2].messages]
    assert "Try them free" in bodies[0] and "studied 40 cards" in bodies[1]


def test_it_is_its_own_section_after_the_guide_emails():
    names = list(all_previews())
    assert names.index(FOLLOW_UPS) == names.index("Free guides and sign-up") + 1


def test_switched_off_and_without_an_address_it_says_so(settings):
    settings.FOLLOW_UP_EMAILS_ON, settings.POSTAL_ADDRESS = False, ""
    day_one = follow_up_previews()[0]
    assert "Switched off" in day_one.when and "set POSTAL_ADDRESS" in html_part(day_one.messages[0])


def test_switched_on_it_says_so(settings):
    settings.FOLLOW_UP_EMAILS_ON, settings.POSTAL_ADDRESS = True, "PO Box 1"
    assert follow_up_previews()[0].when.endswith("Switched on.")


def test_every_preview_has_the_unsubscribe_link_and_no_template_left():
    for msg in (m for p in follow_up_previews() for m in p.messages):
        assert "/free/unsubscribe/" in msg.body and "{{" not in msg.body and "{%" not in msg.body, msg.subject


def test_building_them_saves_nothing():
    follow_up_previews()
    assert not Lead.objects.exists() and not FollowUp.objects.exists()


def test_the_page_shows_the_section(client: Client):
    tutor = get_user_model().objects.create_user("sensei", "sensei@example.com", "pw", role="tutor")
    client.force_login(tutor)
    page = client.get(reverse("email_previews")).content.decode()
    assert FOLLOW_UPS in page and "The one-letter trick for manga sound effects" in page
