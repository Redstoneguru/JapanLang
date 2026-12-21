"""The second newsletter ask: a one-click yes on the download page, and a line in the email."""

import pytest
from django.urls import reverse

from leads.emails import confirmation_email
from leads.guides import find_guide
from leads.models import Lead
from leads.newsletter import already_subscribed, should_ask, subscribe

pytestmark = pytest.mark.django_db
SLUG = "manga-sound-effects"
ASK = "Want one short Japanese lesson a week?"
EMAIL_LINE = "You can say yes on the download page."


def lead(ticked=False, guide=SLUG) -> Lead:
    return Lead.record("mia@example.com", guide, "", ticked, {})


def confirmed(ticked=False) -> Lead:
    row = lead(ticked)
    row.confirm()
    return row


def thanks_page(client, row) -> str:
    return client.get(reverse("guide_thanks", args=[row.token])).content.decode()


def test_ask_when_they_didnt_tick_the_box():
    assert should_ask(lead())


def test_no_ask_when_they_ticked_it():
    assert not should_ask(lead(ticked=True))


def test_no_ask_when_they_said_yes_on_another_guide():
    subscribe(confirmed())
    assert already_subscribed("mia@example.com") and not should_ask(lead(guide="learn-hiragana"))


def test_subscribe_records_consent_with_its_date():
    row = confirmed()
    subscribe(row)
    row.refresh_from_db()
    assert row.marketing_consent and row.consent_at is not None


def test_thanks_page_offers_the_one_click_yes(client):
    page = thanks_page(client, confirmed())
    assert ASK in page and "Yes, send me lessons" in page


def test_thanks_page_skips_the_ask_for_subscribers(client):
    assert ASK not in thanks_page(client, confirmed(ticked=True))


def test_clicking_yes_subscribes_and_says_so(client):
    row = confirmed()
    response = client.post(reverse("guide_join", args=[row.token]), follow=True)
    row.refresh_from_db()
    assert row.marketing_consent and "on the list. We" in response.content.decode()
    assert ASK not in response.content.decode()


def test_yes_needs_a_post(client):
    assert client.get(reverse("guide_join", args=[confirmed().token])).status_code == 405


def test_yes_needs_a_confirmed_email(client):
    row = lead()
    assert client.post(reverse("guide_join", args=[row.token])).status_code == 404
    row.refresh_from_db()
    assert not row.marketing_consent


def test_email_mentions_the_download_page_ask_when_they_didnt_tick():
    msg = confirmation_email(lead(), find_guide(SLUG))
    assert EMAIL_LINE in msg.body and EMAIL_LINE in msg.alternatives[0][0]


def test_email_leaves_it_out_when_they_ticked():
    msg = confirmation_email(lead(ticked=True), find_guide(SLUG))
    assert EMAIL_LINE not in msg.body and EMAIL_LINE not in msg.alternatives[0][0]
