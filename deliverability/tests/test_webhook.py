"""The Postmark webhook page: refuses strangers, records hard bounces and complaints."""

import json

import pytest
from django.urls import reverse

from deliverability.models import EmailProblem

from .conftest import basic_auth, postmark_bounce, postmark_complaint

pytestmark = pytest.mark.django_db
URL = "/webhooks/postmark/"


def post(client, body, **headers):
    return client.post(URL, json.dumps(body), content_type="application/json", **headers)


def test_url_name():
    assert reverse("postmark_webhook") == URL


def test_refused_without_a_configured_password(client, settings):
    settings.ANYMAIL = {}
    assert post(client, postmark_bounce()).status_code == 400
    assert not EmailProblem.objects.exists()


def test_refused_with_the_wrong_password(client, webhook_secret):
    assert post(client, postmark_bounce(), **basic_auth("postmark:wrong")).status_code == 400
    assert not EmailProblem.objects.exists()


def test_hard_bounce_is_recorded(client, webhook_secret):
    assert post(client, postmark_bounce(), **basic_auth(webhook_secret)).status_code == 200
    problem = EmailProblem.objects.get()
    assert (problem.email, problem.kind) == ("kai@example.com", EmailProblem.Kind.BOUNCED)
    assert problem.details == "550 5.1.1 No such user"


def test_spam_complaint_is_recorded(client, webhook_secret):
    post(client, postmark_complaint(), **basic_auth(webhook_secret))
    assert EmailProblem.objects.get().kind == EmailProblem.Kind.COMPLAINED


def test_soft_bounce_is_ignored(client, webhook_secret):
    post(client, postmark_bounce(Type="SoftBounce", TypeCode=4096), **basic_auth(webhook_secret))
    assert not EmailProblem.objects.exists()


def test_repeated_report_is_saved_once(client, webhook_secret):
    for _ in range(2):
        post(client, postmark_bounce(), **basic_auth(webhook_secret))
    assert EmailProblem.objects.count() == 1


def test_delivery_report_is_accepted_and_ignored(client, webhook_secret):
    body = {"RecordType": "Delivery", "MessageID": "abc", "Recipient": "kai@example.com",
            "DeliveredAt": "2026-12-14T16:09:19Z", "Details": "Test delivery", "Tag": "", "Metadata": {}}
    assert post(client, body, **basic_auth(webhook_secret)).status_code == 200
    assert not EmailProblem.objects.exists()
