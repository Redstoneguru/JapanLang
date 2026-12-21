"""The free-guide form asks for an email only, and everything after copes without a name."""

import pytest
from django.core import mail
from django.urls import reverse

from leads.emails import confirmation_email
from leads.forms import GuideRequestForm
from leads.guides import find_guide
from leads.models import Lead

pytestmark = pytest.mark.django_db
SLUG = "manga-sound-effects"
FORM = {"email": "mia@example.com", "website": ""}


def nameless_lead() -> Lead:
    return Lead.record("mia@example.com", SLUG, "", False, {})


def test_form_has_no_name_field():
    assert list(GuideRequestForm.base_fields) == ["email", "marketing_consent", "website"]


def test_email_box_brings_up_autofill():
    attrs = GuideRequestForm().fields["email"].widget.attrs
    assert attrs["autocomplete"] == "email" and attrs["placeholder"]


def test_an_email_alone_sends_the_guide(client):
    response = client.post(reverse("guide_page", args=[SLUG]), FORM)
    assert response.url == reverse("guide_sent", args=[SLUG])
    assert Lead.objects.get().first_name == "" and len(mail.outbox) == 1


def test_page_shows_no_name_box(client):
    page = client.get(reverse("guide_page", args=[SLUG])).content.decode()
    assert 'name="email"' in page and 'name="first_name"' not in page


def test_email_greets_a_nameless_lead_as_there():
    msg = confirmation_email(nameless_lead(), find_guide(SLUG))
    assert "Hi there," in msg.body and "Hi there," in msg.alternatives[0][0]


def test_thanks_page_reads_well_without_a_name(client):
    lead = nameless_lead()
    lead.confirm()
    page = client.get(reverse("guide_thanks", args=[lead.token])).content.decode()
    assert "Here's your guide</h1>" in page


def test_page_reads_title_points_cover_then_form(client):
    """The pitch, its three points, then the email box last (phones move the points below with CSS)."""
    page = client.get(reverse("guide_page", args=[SLUG])).content.decode()
    order = [page.index(mark) for mark in ('class="guide-head"', 'class="guide-inside"', "guide-cover", 'class="email-form"')]
    assert order == sorted(order)


def test_nothing_but_small_print_near_the_button(client):
    page = client.get(reverse("guide_page", args=[SLUG])).content.decode()
    assert "What's inside" not in page and 'class="helptext"' not in page
    assert "We never share your email. Reply to any email to stop them." in page


def test_page_shows_no_template_comments(client):
    page = client.get(reverse("guide_page", args=[SLUG])).content.decode()
    assert "{#" not in page and "Desktop: the cover" not in page
