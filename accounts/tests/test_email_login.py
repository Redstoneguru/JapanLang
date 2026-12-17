import pytest
from django.contrib.auth import authenticate, get_user_model
from django.db import IntegrityError, transaction
from django.urls import reverse

User = get_user_model()
pytestmark = pytest.mark.django_db


def test_log_in_with_email_in_any_case(learner):
    assert authenticate(username="MIA@example.com", password="Kana-2027!") == learner


def test_log_in_with_username_still_works(learner):
    assert authenticate(username="mia", password="Kana-2027!") == learner


def test_wrong_password_fails(learner):
    assert authenticate(username="mia@example.com", password="nope") is None


def test_two_accounts_cant_share_an_email_whatever_its_case(learner):
    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create_user("mia2", email="MIA@example.com", password="Kana-2027!")
    User.objects.create_user("old1", email="", password="pw")
    User.objects.create_user("old2", email="", password="pw")  # blank emails are still allowed


def test_login_page_accepts_an_email(client, learner):
    response = client.post(reverse("login"), {"username": "mia@example.com", "password": "Kana-2027!"})
    assert response.status_code == 302 and response.url == reverse("home")


def test_login_page_offers_sign_up_and_password_reset(client):
    page = client.get(reverse("login")).content.decode()
    assert f'href="{reverse("start")}"' in page and reverse("password_reset") in page and "Email or username" in page
