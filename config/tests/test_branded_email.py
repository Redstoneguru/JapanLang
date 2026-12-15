"""BrandedEmail: one email, two matching parts (plain text and on-brand HTML)."""

import json
from unittest.mock import MagicMock, patch

import pytest
from django.core.mail import EmailMessage

from config.branded_email import BRAND_NAME, BrandedEmail, brand_context, html_part
from config.email_config import mailers
from config.mail import tagged

TEMPLATE = "scheduling/emails/trial_followup_3"


@pytest.fixture
def context():
    return {"lesson": MagicMock(attendee_name="Mia Tanaka"), "greeting_name": "Mia", "pick_url": "https://x.test/pick/",
            "has_account": True, "tutor_name": "Alex"}


def test_brand_context_reads_the_site_url(settings):
    settings.SITE_URL = "https://japanlang.com/"
    context = brand_context()
    assert context["brand_name"] == BRAND_NAME and context["tagline"]
    assert (context["site_url"], context["site_host"]) == ("https://japanlang.com", "japanlang.com")


def test_template_name_works_with_or_without_an_extension(context):
    assert BrandedEmail(TEMPLATE + ".txt", context).template == TEMPLATE
    assert BrandedEmail(TEMPLATE + ".html", context).template == TEMPLATE


def test_message_has_the_text_as_body_and_the_html_as_its_alternative(context, settings):
    settings.DEFAULT_FROM_EMAIL = "JapanLang <lessons@japanlang.com>"
    msg = BrandedEmail(TEMPLATE, context).message("A subject", ["mia@example.com"], ["alex@example.com"])
    assert msg.from_email == settings.DEFAULT_FROM_EMAIL and msg.reply_to == ["alex@example.com"]
    assert "Hi Mia," in msg.body and "<" not in msg.body.replace("<<", "")
    html = html_part(msg)
    assert "<!DOCTYPE html>" in html
    assert "<title>A subject</title>" in html and "日本語" in html and "https://x.test/pick/" in html


def test_a_given_sender_wins_over_the_default(context):
    msg = BrandedEmail(TEMPLATE, context).message("S", ["mia@example.com"], from_email="other@example.com")
    assert msg.from_email == "other@example.com"


def test_text_and_html_carry_the_same_signature_and_footer(context, settings):
    settings.SITE_URL = "https://japanlang.com"
    email = BrandedEmail(TEMPLATE, context)
    for part in (email.text(), email.html()):
        assert "Best wishes" in part and "Alex" in part and "japanlang.com" in part
        assert "One-to-one Japanese lessons" in part and "receiving this email" in part


def test_without_a_tutor_name_it_signs_as_the_team(context):
    email = BrandedEmail(TEMPLATE, context | {"tutor_name": ""})
    assert "The JapanLang team" in email.text() and "The JapanLang team" in email.html()


def test_html_part_is_empty_for_a_plain_email():
    assert html_part(EmailMessage("S", "body", "a@example.com", ["b@example.com"])) == ""


def test_postmark_receives_both_parts(context, settings):
    settings.MAILERS = mailers({"POSTMARK_SERVER_TOKEN": "token"})
    reply = MagicMock(status_code=200)
    reply.json.return_value = {"To": "mia@example.com", "MessageID": "abc", "ErrorCode": 0, "Message": "OK"}
    with patch("requests.Session.request", return_value=reply) as request:
        tagged(BrandedEmail(TEMPLATE, context).message("S", ["mia@example.com"]), "followup-3").send()
    data = json.loads(request.call_args.kwargs["data"])
    assert "Hi Mia," in data["TextBody"] and "日本語" in data["HtmlBody"]
