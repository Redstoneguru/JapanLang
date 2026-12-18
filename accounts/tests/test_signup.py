from urllib.parse import urlsplit

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from accounts.forms import LearnerSignupForm
from accounts.views import SIGNUPS
from flashcards.models import DeckEnrollment
from leads.models import Lead

from .conftest import client_for

User = get_user_model()
pytestmark = pytest.mark.django_db
FORM = {"first_name": "Mia", "email": "Mia@Example.com", "password": "Kana-2027!", "marketing_consent": "on",
        "website": ""}


def sign_up(client, data=None):
    return client.post(reverse("signup"), data or FORM)


# ---------- the form ----------
def test_form_accepts_good_details_and_lowercases_the_email():
    form = LearnerSignupForm(FORM)
    assert form.is_valid() and form.cleaned_data["email"] == "mia@example.com"


def test_form_refuses_an_email_that_already_has_an_account(learner):
    form = LearnerSignupForm({**FORM, "email": "MIA@example.com"})
    assert not form.is_valid() and form.email_taken and "already an account" in str(form.errors["email"])


def test_form_refuses_a_weak_password():
    form = LearnerSignupForm({**FORM, "password": "12345678"})
    assert not form.is_valid() and "password" in form.errors


# ---------- the page ----------
def test_signup_page_is_public(client):
    page = client.get(reverse("signup")).content.decode()
    assert "Create your free account" in page and 'name="password"' in page


def test_logged_in_users_are_sent_home(learner):
    assert client_for(learner).get(reverse("signup")).url == reverse("home")


def test_signing_up_makes_a_logged_in_learner_with_the_default_deck(client, hiragana, mailoutbox):
    response = sign_up(client)
    user = User.objects.get(email="mia@example.com")
    assert response.url == "/study/?mode=new" and user.is_learner and user.check_password("Kana-2027!")
    assert user.username == "mia" and user.name == "Mia"
    assert DeckEnrollment.objects.filter(student=user, deck=hiragana).exists()
    assert "Hiragana" in client.get("/").content.decode()  # logged in: their dashboard, not the public page


def test_signing_up_records_a_lead_whose_consent_waits_for_the_email_link(client, mailoutbox):
    client.get("/?utm_source=tiktok&utm_campaign=hiragana")
    sign_up(client)
    lead = Lead.objects.get()
    assert (lead.guide, lead.consent_pending, lead.utm_source) == (Lead.APP_SIGNUP, True, "tiktok")
    assert not lead.marketing_consent


def test_welcome_email_has_a_link_that_confirms_the_address(client, mailoutbox):
    sign_up(client)
    body = mailoutbox[0].body
    link = next(line for line in body.splitlines() if "/free/confirm/" in line)
    response = client.post(urlsplit(link.strip()).path)
    assert response.url == reverse("home") and Lead.objects.get().is_confirmed


def test_a_taken_email_shows_the_form_again(client, learner, mailoutbox):
    response = sign_up(client, {**FORM, "email": "mia@example.com"})
    assert response.status_code == 200 and User.objects.count() == 1 and not mailoutbox


def test_bots_get_no_account(client, mailoutbox):
    sign_up(client, {**FORM, "website": "http://spam.example"})
    assert not User.objects.exists() and not mailoutbox


def test_too_many_signups_are_refused(client, mailoutbox):
    for n in range(SIGNUPS.per_hour):
        sign_up(client, {**FORM, "email": f"mia{n}@example.com"})
        client.logout()
    response = sign_up(client, {**FORM, "email": "late@example.com"})
    assert "too many sign-ups" in response.content.decode() and User.objects.count() == SIGNUPS.per_hour


def test_welcome_email_is_tagged(client, mailoutbox):
    sign_up(client)
    assert mailoutbox[0].tags == ["learner-welcome"]


def test_the_marketing_box_names_the_benefit_how_often_and_the_way_out(client):
    page = client.get(reverse("signup")).content.decode()
    assert "<b>Send me one short Japanese lesson a week (coming soon).</b>" in page and "Unsubscribe anytime." in page
    assert "(optional)" not in page and 'name="marketing_consent"' in page and "checked" not in page.split('name="marketing_consent"')[1][:40]
