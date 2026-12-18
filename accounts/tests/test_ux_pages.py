"""Pages that help people who'd otherwise be stuck: changing their email, error pages,
the privacy page and footer, the learner's trial link and home bar, expired welcome links,
and the tutor deleting an account."""

from datetime import timedelta
from urllib.parse import urlsplit

import pytest
from django.core import signing
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from leads.confirm import SALT, confirm_url
from leads.models import Lead
from scheduling.models import Lesson, Prospect

from .conftest import client_for

pytestmark = pytest.mark.django_db


# ---------- U1: changing your own email ----------
def test_changing_email_unconfirms_it_and_sends_a_link(learner, mailoutbox):
    learner.confirm_email()
    response = client_for(learner).post(reverse("settings"), {"email": "New@Example.com", "current_password": "Kana-2027!",
                                                                     "new_cards_per_day": 10},
                                        follow=True)
    learner.refresh_from_db()
    assert learner.email == "new@example.com" and not learner.email_confirmed
    assert mailoutbox[-1].to == ["new@example.com"] and "click it to confirm" in response.content.decode()


def test_cant_take_another_accounts_email(learner, student):
    client_for(learner).post(reverse("settings"), {"email": "kai@example.com", "new_cards_per_day": 10})
    learner.refresh_from_db()
    assert learner.email == "mia@example.com"


def test_saving_without_changing_email_keeps_it_confirmed(learner, mailoutbox):
    learner.confirm_email()
    client_for(learner).post(reverse("settings"), {"email": "mia@example.com", "new_cards_per_day": 12})
    learner.refresh_from_db()
    assert learner.email_confirmed and mailoutbox == []


# ---------- U3 / U21: error pages, privacy, footer ----------
def test_404_page_helps_people_find_their_way(client, settings):
    settings.DEBUG = False
    page = client.get("/no-such-page/").content.decode()
    assert "We couldn" in page and reverse("trial_book") in page


def test_privacy_page_and_footer(client, settings):
    settings.REPLY_TO_EMAIL = "hello@example.com"
    page = client.get(reverse("privacy")).content.decode()
    assert "Deleting your details" in page and 'href="mailto:hello@example.com"' in page
    assert 'class="site-footer"' in page


# ---------- U6 / U15: the learner's own trial ----------
def trial_for(email, start, status=Lesson.Status.SCHEDULED):
    person = Prospect.objects.create(name="Mia", email=email)
    return Lesson.objects.create(start=start, end=start + timedelta(minutes=15), kind=Lesson.Kind.TRIAL,
                                 prospect=person, status=status)


def test_a_confirmed_learner_with_a_trial_coming_up_sees_it(learner):
    learner.confirm_email()
    trial = trial_for("mia@example.com", timezone.now() + timedelta(days=2))
    page = client_for(learner).get("/").content.decode()
    link = reverse("trial_manage", args=[trial.manage_token])
    assert ">Your trial<" in page and "Your free trial:" in page and link in page


def test_after_a_trial_the_menu_offers_a_lesson(learner):
    learner.confirm_email()
    trial = trial_for("mia@example.com", timezone.now() - timedelta(days=2))
    page = client_for(learner).get("/").content.decode()
    assert ">Book a lesson<" in page and reverse("first_lesson", args=[trial.manage_token]) in page


def test_an_unconfirmed_account_never_sees_the_trial_of_its_email(learner):
    trial = trial_for("mia@example.com", timezone.now() + timedelta(days=2))
    page = client_for(learner).get("/").content.decode()
    assert str(trial.manage_token) not in page and ">Free trial lesson<" in page


# ---------- U14: expired welcome links ----------
def test_an_expired_welcome_link_says_how_to_get_a_new_one(client, learner, monkeypatch):
    lead = Lead.objects.create(email="mia@example.com", first_name="Mia", guide=Lead.APP_SIGNUP)
    code = urlsplit(confirm_url(lead)).path.rstrip("/").split("/")[-1]
    monkeypatch.setattr(signing, "loads", _expired_then_real(signing.loads))
    page = client.get(reverse("lead_confirm", args=[code])).content.decode()
    assert "This confirmation link has expired" in page


def _expired_then_real(real):
    def loads(code, salt=None, max_age=None, **kwargs):
        if max_age is not None and salt == SALT:
            raise signing.SignatureExpired("too old")
        return real(code, salt=salt, **kwargs)
    return loads


# ---------- U20: the tutor deletes an account ----------
def test_tutor_deletes_a_student(tutor, student):
    response = client_for(tutor).post(reverse("tutor_delete_user", args=[student.pk]))
    assert response.status_code == 302 and not User.objects.filter(pk=student.pk).exists()


def test_a_student_with_lessons_coming_up_isnt_deleted(tutor, student):
    start = timezone.now() + timedelta(days=2)
    Lesson.objects.create(start=start, end=start + timedelta(hours=1), student=student)
    client_for(tutor).post(reverse("tutor_delete_user", args=[student.pk]))
    assert User.objects.filter(pk=student.pk).exists()


def test_only_the_tutor_can_delete_accounts(learner, student):
    response = client_for(learner).post(reverse("tutor_delete_user", args=[student.pk]))
    assert response.status_code in (302, 403) and User.objects.filter(pk=student.pk).exists()
