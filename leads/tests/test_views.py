from urllib.parse import urlsplit

import pytest
from django.urls import reverse

from leads.confirm import confirm_url
from leads.models import Lead
from leads.views import REQUESTS

pytestmark = pytest.mark.django_db
SLUG = "manga-sound-effects"
FORM = {"email": "mia@example.com", "marketing_consent": "on", "website": ""}


def ask(client, data=None, query=""):
    return client.post(reverse("guide_page", args=[SLUG]) + query, data or FORM)


def confirmed_lead():
    lead = Lead.record("mia@example.com", SLUG, "Mia", False, {})
    lead.confirm()
    return lead


# ---------- home page (bio link) ----------
def test_home_page_is_public_and_lists_every_guide(client):
    page = client.get("/").content.decode()
    assert "Learn Japanese from the Manga You Love" in page
    for slug in ("manga-sound-effects", "manga-vs-real-japanese", "top-100-manga-words"):
        assert reverse("guide_page", args=[slug]) in page
    assert reverse("trial_book") in page and reverse("login") in page


def test_utm_tags_from_the_home_page_reach_the_lead(client, mailoutbox):
    client.get("/?utm_source=instagram&utm_campaign=bio")
    ask(client)
    lead = Lead.objects.get()
    assert (lead.utm_source, lead.utm_campaign) == ("instagram", "bio")


# ---------- guide page ----------
def test_guide_page_shows_the_form_and_other_guides(client):
    page = client.get(reverse("guide_page", args=[SLUG])).content.decode()
    assert "Manga Sound Effects Decoded" in page and 'name="email"' in page
    assert reverse("guide_page", args=["top-100-manga-words"]) in page


def test_unknown_guide_is_a_404(client):
    assert client.get("/free/nope/").status_code == 404


def test_asking_saves_the_lead_emails_the_link_and_says_check_your_inbox(client, mailoutbox):
    response = ask(client)
    assert response.status_code == 302 and response.url == reverse("guide_sent", args=[SLUG])
    lead = Lead.objects.get()
    assert lead.consent_pending and not lead.marketing_consent  # counts once they click the link
    assert len(mailoutbox) == 1 and confirm_url(lead) in mailoutbox[0].body
    assert "mia@example.com" in client.get(response.url).content.decode()


def test_the_consent_box_is_optional(client, mailoutbox):
    ask(client, {**FORM, "marketing_consent": ""})
    assert not Lead.objects.get().consent_pending


def test_a_bad_email_shows_the_form_again(client, mailoutbox):
    response = ask(client, {**FORM, "email": "not-an-email"})
    assert response.status_code == 200 and not Lead.objects.exists() and not mailoutbox


def test_bots_see_success_but_nothing_is_saved_or_sent(client, mailoutbox):
    response = ask(client, {**FORM, "website": "http://spam.example"})
    assert response.status_code == 302 and not Lead.objects.exists() and not mailoutbox


def test_too_many_requests_are_refused(client, mailoutbox):
    for n in range(REQUESTS.per_hour):  # different addresses: one address gets at most 5 emails a day anyway
        ask(client, {**FORM, "email": f"mia{n}@example.com"})
    response = ask(client, {**FORM, "email": "one.more@example.com"})
    assert response.status_code == 200 and "too many requests" in response.content.decode()
    assert len(mailoutbox) == REQUESTS.per_hour


# ---------- confirm link ----------
def test_opening_the_link_shows_an_auto_submitting_page_without_confirming(client):
    lead = Lead.record("mia@example.com", SLUG, "Mia", False, {})
    page = client.get(urlsplit(confirm_url(lead)).path).content.decode()
    lead.refresh_from_db()
    assert "data-auto-submit" in page and not lead.is_confirmed


def test_submitting_confirms_and_goes_to_the_download_page(client):
    lead = Lead.record("mia@example.com", SLUG, "Mia", False, {})
    response = client.post(urlsplit(confirm_url(lead)).path)
    lead.refresh_from_db()
    assert lead.is_confirmed and response.url == reverse("guide_thanks", args=[lead.token])


def test_an_already_confirmed_link_goes_straight_to_the_download_page(client):
    lead = confirmed_lead()
    response = client.get(urlsplit(confirm_url(lead)).path)
    assert response.url == reverse("guide_thanks", args=[lead.token])


def test_a_bad_link_says_so(client):
    response = client.get(reverse("lead_confirm", args=["bad-code"]))
    assert response.status_code == 404 and "doesn't work" in response.content.decode()


# ---------- thank-you page and download ----------
def test_thanks_page_has_the_download_and_a_trial_link_tagged_with_the_guide(client):
    lead = confirmed_lead()
    page = client.get(reverse("guide_thanks", args=[lead.token])).content.decode()
    assert reverse("guide_download", args=[lead.token]) in page
    assert reverse("trial_book") + "?from=Manga%20Sound%20Effects%20Decoded" in page


def test_unconfirmed_leads_cant_open_the_thanks_page_or_download(client, pdf_dir):
    lead = Lead.record("mia@example.com", SLUG, "Mia", False, {})
    assert client.get(reverse("guide_thanks", args=[lead.token])).status_code == 404
    assert client.get(reverse("guide_download", args=[lead.token])).status_code == 404


def test_download_serves_the_pdf(client, pdf_dir):
    response = client.get(reverse("guide_download", args=[confirmed_lead().token]))
    assert response["Content-Type"] == "application/pdf" and f"{SLUG}.pdf" in response["Content-Disposition"]
    assert b"".join(response.streaming_content) == b"%PDF-1.4 fake"


def test_download_is_a_404_when_the_pdf_isnt_built(client, tmp_path, settings):
    settings.LEAD_MAGNET_PDF_DIR = tmp_path
    assert client.get(reverse("guide_download", args=[confirmed_lead().token])).status_code == 404


# ---------- what's next (linked from the PDF) ----------
def test_whats_next_page_repeats_the_pdfs_headline_and_links_to_a_tagged_trial(client):
    page = client.get(reverse("guide_next", args=[SLUG])).content.decode()
    assert "You can read the sound effects. Ready for the speech bubbles?" in page
    assert reverse("trial_book") + "?from=Manga%20Sound%20Effects%20Decoded" in page
    assert reverse("guide_page", args=["manga-vs-real-japanese"]) in page


# ---------- free flashcards on the public pages ----------
def test_home_page_shows_the_free_flashcards(client):
    from flashcards.models import Deck
    deck = Deck.objects.create(title="Hiragana", is_library=True, is_default=True)
    deck.cards.create(front="あ", back="a")
    page = client.get("/").content.decode()
    assert "free flashcards →" in page and f'href="{reverse("start")}"' in page
    assert "<li>Hiragana</li>" in page and 'class="demo-card"' in page and "demo_cards.js" in page
    assert page.index(f'href="{reverse("start")}"') < page.index('id="guides"')


def test_thanks_and_next_pages_offer_the_free_flashcards(client):
    lead = confirmed_lead()
    for url in (reverse("guide_thanks", args=[lead.token]), reverse("guide_next", args=[SLUG])):
        assert f'href="{reverse("start")}"' in client.get(url).content.decode()


def test_logged_in_users_are_sent_to_their_flashcards_instead(client, django_user_model):
    client.force_login(django_user_model.objects.create_user("mia", password="pw", role="learner"))
    page = client.get(reverse("guide_next", args=[SLUG])).content.decode()
    assert "Go to your flashcards" in page and f'href="{reverse("start")}"' not in page


def test_confirming_a_flashcard_signup_goes_home(client):
    lead = Lead.record("mia@example.com", Lead.APP_SIGNUP, "Mia", False, {})
    page = client.get(urlsplit(confirm_url(lead)).path).content.decode()
    assert "Confirming your email" in page
    response = client.post(urlsplit(confirm_url(lead)).path)
    assert response.url == reverse("home")
