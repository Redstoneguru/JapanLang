"""The "Please confirm your email address" banner: quiet on the first day, closable for a
week, and never stacked under another message."""

from datetime import timedelta

import pytest
from django.contrib import messages
from django.test import RequestFactory
from django.urls import reverse
from django.utils import timezone

from accounts.confirm_banner import CLOSED_FOR, SESSION_KEY, ConfirmBanner
from accounts.models import User

from .conftest import client_for

pytestmark = pytest.mark.django_db
BANNER = "Please confirm your email address"


def joined_days_ago(user, days) -> User:
    User.objects.filter(pk=user.pk).update(date_joined=timezone.now() - timedelta(days=days))
    user.refresh_from_db()
    return user


def page_for(user) -> str:
    return client_for(user).get(reverse("deck_list")).content.decode()


def banner_for(user, session=None, now=None) -> ConfirmBanner:
    request = RequestFactory().get("/")
    request.user, request.session = user, session if session is not None else {}
    return ConfirmBanner(request, now=now)


def test_a_new_account_sees_no_banner_on_its_first_day(learner):
    assert BANNER not in page_for(learner)


def test_the_banner_shows_from_the_second_day(learner):
    assert BANNER in page_for(joined_days_ago(learner, 2))


def test_confirmed_tutor_or_no_email_never_see_it(learner, tutor):
    old = joined_days_ago(learner, 2)
    assert not banner_for(joined_days_ago(tutor, 2)).shows()
    old.email = ""
    assert not banner_for(old).shows()
    old.email = "mia@example.com"
    old.confirm_email()
    assert not banner_for(old).shows()


def test_close_hides_it_for_a_week(learner):
    old, session, now = joined_days_ago(learner, 2), {}, timezone.now()
    banner_for(old, session, now).close()
    assert not banner_for(old, session, now + CLOSED_FOR - timedelta(minutes=1)).shows()
    assert banner_for(old, session, now + CLOSED_FOR + timedelta(minutes=1)).shows()


def test_the_close_button_goes_back_to_the_page(learner):
    client = client_for(joined_days_ago(learner, 2))
    response = client.post(reverse("close_confirm_banner"), {"next": reverse("deck_list")})
    assert response.url == reverse("deck_list") and SESSION_KEY in client.session
    assert BANNER not in client.get(reverse("deck_list")).content.decode()


def test_the_close_button_never_sends_people_off_site(learner):
    response = client_for(learner).post(reverse("close_confirm_banner"), {"next": "https://evil.example/"})
    assert response.url == reverse("home")


def test_a_message_on_the_page_holds_the_banner_back(learner):
    client = client_for(joined_days_ago(learner, 2))
    page = client.post(reverse("resend_my_confirmation"), {"next": reverse("deck_list")}, follow=True)
    text = page.content.decode()
    assert "confirmation link" in text and BANNER not in text
    assert BANNER in client.get(reverse("deck_list")).content.decode()


def test_signing_up_lands_on_the_first_cards_with_nothing_above_them(client, mailoutbox):
    form = {"first_name": "Mia", "email": "mia@example.com", "password": "Kana-2027!", "website": ""}
    response = client.post(reverse("signup"), form, follow=True)
    page = response.content.decode()
    assert BANNER not in page and "Welcome! Your decks are ready" not in page
    assert not list(messages.get_messages(response.wsgi_request))
