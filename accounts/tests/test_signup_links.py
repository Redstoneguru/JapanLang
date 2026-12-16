"""After a trial: the sign-up link email, the prospect page's next step, and joining by themselves."""

from unittest import mock
from urllib.parse import parse_qs, urlsplit

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from accounts.signup_links import ProspectAccount, send_signup_link, signup_link_email, signup_url
from config.branded_email import html_part
from leads.confirm import confirm_url
from leads.models import Lead
from scheduling.models import Lesson, Prospect

from .conftest import client_for

pytestmark = pytest.mark.django_db


@pytest.fixture
def prospect():
    """Someone who confirmed a trial, so they're on the Prospects page."""
    p = Prospect.objects.create(name="Ren Sato", email="ren@example.com")
    start = timezone.now() - timezone.timedelta(days=1)
    Lesson.objects.create(kind=Lesson.Kind.TRIAL, prospect=p, start=start, end=start + timezone.timedelta(minutes=15))
    return p


def sign_up_as_ren(client):
    client.post(reverse("signup"), {"first_name": "Ren", "email": "ren@example.com", "password": "Hiragana-2027!",
                                    "website": ""})
    return User.objects.get(email="ren@example.com")


# ---------- the email ----------
def test_the_link_opens_sign_up_with_their_name_and_email(prospect):
    url = urlsplit(signup_url(prospect))
    assert url.path == reverse("signup") and parse_qs(url.query) == {"first_name": ["Ren"], "email": ["ren@example.com"]}


def test_the_email_greets_them_and_carries_the_link(prospect):
    msg = signup_link_email(prospect)
    assert msg.to == ["ren@example.com"] and msg.tags == ["signup-link"] and "Hi Ren," in msg.body
    assert signup_url(prospect) in msg.body and "Create my account" in html_part(msg)


def test_sending_records_when(prospect, mailoutbox):
    assert send_signup_link(prospect) and len(mailoutbox) == 1
    prospect.refresh_from_db()
    assert prospect.signup_link_sent_at is not None


def test_a_failed_send_records_nothing(prospect):
    with mock.patch("accounts.signup_links.signup_link_email", side_effect=OSError):
        assert not send_signup_link(prospect)
    prospect.refresh_from_db()
    assert prospect.signup_link_sent_at is None


def test_the_sign_up_page_fills_in_the_link_details(client):
    page = client.get(reverse("signup") + "?first_name=Ren&email=ren@example.com").content.decode()
    assert 'value="Ren"' in page and 'value="ren@example.com"' in page


# ---------- where a prospect stands ----------
def test_states(prospect, tutor):
    assert ProspectAccount(prospect).state == ProspectAccount.NO_ACCOUNT
    ren = User.objects.create_user("ren", email="REN@example.com", password="pw", role=User.Role.LEARNER)
    assert ProspectAccount(prospect).state == ProspectAccount.UNCONFIRMED
    ren.confirm_email()
    assert ProspectAccount(prospect).state == ProspectAccount.READY
    prospect.student = ren
    assert ProspectAccount(prospect).state == ProspectAccount.STUDENT


def test_the_tutors_own_account_never_counts(prospect, tutor):
    prospect.email = tutor.email
    assert ProspectAccount(prospect).state == ProspectAccount.NO_ACCOUNT


# ---------- the prospect page ----------
def page(tutor, prospect) -> str:
    return client_for(tutor).get(reverse("prospect_detail", args=[prospect.pk])).content.decode()


def test_no_account_offers_the_sign_up_link(tutor, prospect, mailoutbox):
    assert "Email them a sign-up link" in page(tutor, prospect)
    response = client_for(tutor).post(reverse("prospect_send_signup_link", args=[prospect.pk]), follow=True)
    assert len(mailoutbox) == 1 and "become a student automatically" in response.content.decode()
    assert "Send it again" in page(tutor, prospect)


def test_an_unconfirmed_account_offers_a_resend(tutor, prospect, mailoutbox):
    ren = User.objects.create_user("ren", email="ren@example.com", password="pw", role=User.Role.LEARNER)
    assert "email not confirmed" in page(tutor, prospect)
    next_url = reverse("prospect_detail", args=[prospect.pk])
    response = client_for(tutor).post(reverse("resend_confirmation_for", args=[ren.pk]), {"next": next_url})
    assert response.url == next_url and mailoutbox[0].to == ["ren@example.com"]


def test_a_confirmed_account_can_be_made_a_student(tutor, prospect):
    ren = User.objects.create_user("ren", email="ren@example.com", password="pw", role=User.Role.LEARNER)
    ren.confirm_email()
    assert reverse("prospect_make_student", args=[prospect.pk]) in page(tutor, prospect)
    response = client_for(tutor).post(reverse("prospect_make_student", args=[prospect.pk]))
    ren.refresh_from_db()
    prospect.refresh_from_db()
    assert response.url == reverse("student_detail", args=[ren.pk])
    assert ren.role == User.Role.STUDENT and prospect.student == ren and prospect.lessons.get().student == ren


def test_a_confirmed_student_account_just_gets_the_trials(tutor, prospect, student):
    student.email = "ren@example.com"
    student.confirm_email()
    student.save()
    client_for(tutor).post(reverse("prospect_make_student", args=[prospect.pk]))
    prospect.refresh_from_db()
    assert prospect.student == student


def test_the_server_refuses_without_a_confirmed_account(tutor, prospect):
    User.objects.create_user("ren", email="ren@example.com", password="pw", role=User.Role.LEARNER)
    response = client_for(tutor).post(reverse("prospect_make_student", args=[prospect.pk]), follow=True)
    prospect.refresh_from_db()
    assert prospect.student is None and "confirmed email" in response.content.decode()


def test_only_the_tutor_can_use_the_prospect_buttons(student, prospect, mailoutbox):
    c = client_for(student)
    for name in ("prospect_make_student", "prospect_send_signup_link"):
        assert c.post(reverse(name, args=[prospect.pk])).status_code in (302, 403)
    prospect.refresh_from_db()
    assert prospect.student is None and mailoutbox == []


# ---------- the whole way through ----------
def test_signing_up_from_the_link_and_confirming_makes_them_a_student(client, prospect, mailoutbox):
    send_signup_link(prospect)
    ren = sign_up_as_ren(client)
    assert ren.role == User.Role.LEARNER  # not yet: the email isn't proved
    client.post(urlsplit(confirm_url(Lead.objects.get(email="ren@example.com"))).path)
    ren.refresh_from_db()
    prospect.refresh_from_db()
    assert ren.role == User.Role.STUDENT and prospect.student == ren and prospect.lessons.get().student == ren


def test_signing_up_without_a_link_stays_a_learner_after_confirming(client, prospect):
    ren = sign_up_as_ren(client)
    client.post(urlsplit(confirm_url(Lead.objects.get(email="ren@example.com"))).path)
    ren.refresh_from_db()
    assert ren.email_confirmed and ren.role == User.Role.LEARNER


def test_the_welcome_link_says_they_are_now_a_student(client, prospect):
    send_signup_link(prospect)
    sign_up_as_ren(client)
    page = client.post(urlsplit(confirm_url(Lead.objects.get(email="ren@example.com"))).path, follow=True)
    assert "You&#x27;re now a student" in page.content.decode()


def test_the_welcome_link_without_an_invitation_just_confirms(client, prospect):
    sign_up_as_ren(client)
    page = client.post(urlsplit(confirm_url(Lead.objects.get(email="ren@example.com"))).path, follow=True).content.decode()
    assert "Thanks, your email is confirmed." in page and "now a student" not in page
