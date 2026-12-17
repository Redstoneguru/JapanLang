"""A second free guide for someone who confirmed one in this browser: one click, no form and no
second confirmation email (leads/remembered_lead.py, leads/repeat_guide.py)."""

from urllib.parse import urlsplit

import pytest
from django.http import HttpResponse
from django.urls import reverse

from accounts.proved_email import SESSION_KEY as PROVED
from leads.confirm import confirm_url
from leads.models import Lead
from leads.remembered_lead import COOKIE, remember_lead, remembered_lead

pytestmark = pytest.mark.django_db
FIRST, SECOND = "manga-sound-effects", "top-100-manga-words"


def confirm_first(client, consent=False) -> Lead:
    """Ask for the first guide and open the emailed link in this browser."""
    lead = Lead.record("mia@example.com", FIRST, "Mia", consent, {})
    client.post(urlsplit(confirm_url(lead)).path)
    lead.refresh_from_db()
    return lead


def second_page(client, query="") -> str:
    return client.get(reverse("guide_page", args=[SECOND]) + query).content.decode()


def get_second(client, data=None):
    return client.post(reverse("guide_page", args=[SECOND]), data or {})


def test_confirming_remembers_the_guide_and_proves_the_email(client):
    lead = confirm_first(client)
    assert COOKIE in client.cookies and client.cookies[COOKIE]["httponly"]
    assert client.session[PROVED] == lead.email  # signing up here needn't confirm it again


def test_another_guide_page_offers_one_click(client):
    confirm_first(client)
    page = second_page(client)
    assert "Get it now" in page and "mia@example.com" in page and "No email to confirm this time" in page
    assert 'name="first_name"' not in page and 'name="email"' not in page


def test_one_click_confirms_the_new_guide_without_an_email(client, mailoutbox):
    confirm_first(client)
    mailoutbox.clear()
    response = get_second(client)
    lead = Lead.objects.get(email="mia@example.com", guide=SECOND)
    assert lead.is_confirmed and lead.first_name == "Mia"
    assert response.url == reverse("guide_thanks", args=[lead.token]) and mailoutbox == []


def test_a_ticked_box_counts_at_once(client):
    confirm_first(client)
    get_second(client, {"marketing_consent": "on"})
    lead = Lead.objects.get(guide=SECOND)
    assert lead.marketing_consent and not lead.consent_pending


def test_no_box_when_they_already_said_yes(client):
    confirm_first(client, consent=True)
    assert 'name="marketing_consent"' not in second_page(client)


def test_box_offered_when_they_said_no(client):
    confirm_first(client)
    assert 'name="marketing_consent"' in second_page(client)


def test_a_different_email_gets_the_full_form(client):
    confirm_first(client)
    page = second_page(client, "?other=1")
    assert 'name="email"' in page and "Get it now" not in page


def test_the_full_form_with_a_different_email_still_sends_a_link(client, mailoutbox):
    confirm_first(client)
    mailoutbox.clear()
    data = {"first_name": "Ken", "email": "ken@example.com", "website": ""}
    client.post(reverse("guide_page", args=[SECOND]) + "?other=1", data)
    assert not Lead.objects.get(email="ken@example.com").is_confirmed and len(mailoutbox) == 1


def test_a_new_browser_gets_the_full_form(client):
    page = second_page(client)
    assert 'name="email"' in page and "Get it now" not in page


def test_a_tampered_cookie_is_ignored(client):
    confirm_first(client)
    client.cookies[COOKIE] = client.cookies[COOKIE].value + "x"
    assert "Get it now" not in second_page(client)


def test_a_deleted_lead_is_forgotten(client):
    confirm_first(client).delete()
    assert "Get it now" not in second_page(client)


def test_an_unconfirmed_lead_is_never_remembered(rf):
    lead = Lead.record("mia@example.com", FIRST, "Mia", False, {})
    request = rf.get("/")
    request.COOKIES[COOKIE] = _signed(lead)
    assert remembered_lead(request) is None


def test_logging_out_forgets_the_guide(client, learner):
    confirm_first(client)
    client.force_login(learner)
    response = client.post(reverse("logout"))
    assert response.cookies[COOKIE].value == "" and "Get it now" not in second_page(client)


def _signed(lead) -> str:
    response = HttpResponse()
    remember_lead(response, lead)
    return response.cookies[COOKIE].value
