from datetime import timedelta
from unittest.mock import patch
from urllib.parse import urlsplit

import pytest
from django.core import signing
from django.utils import timezone

from leads.confirm import SALT, confirm_url, lead_for_code
from leads.emails import confirmation_email, send_confirmation
from leads.guides import find_guide
from leads.models import Lead

pytestmark = pytest.mark.django_db
GUIDE = find_guide("manga-sound-effects")


@pytest.fixture
def lead():
    return Lead.record("mia@example.com", GUIDE.slug, "Mia", False, {})


def code_in(url: str) -> str:
    return urlsplit(url).path.rstrip("/").split("/")[-1]


def test_confirm_url_leads_back_to_the_lead(lead):
    assert lead_for_code(code_in(confirm_url(lead))) == lead


def test_a_tampered_code_finds_nothing(lead):
    assert lead_for_code(code_in(confirm_url(lead)) + "x") is None


def test_an_old_code_finds_nothing(lead):
    code = signing.dumps(str(lead.token), salt=SALT)
    with patch("django.core.signing.time.time", return_value=timezone.now().timestamp() + timedelta(days=8).total_seconds()):
        assert lead_for_code(code) is None


def test_email_has_the_link_name_and_guide(lead, settings):
    settings.SITE_URL = "https://japanlang.test"
    msg = confirmation_email(lead, GUIDE)
    assert msg.to == ["mia@example.com"] and GUIDE.title in msg.subject
    assert "Hi Mia" in msg.body and confirm_url(lead) in msg.body and "https://japanlang.test/free/confirm/" in msg.body


def test_send_confirmation_sends_one_email(lead, mailoutbox):
    send_confirmation(lead, GUIDE)
    assert len(mailoutbox) == 1


def test_a_sending_failure_is_logged_not_raised(lead, caplog):
    with patch("django.core.mail.EmailMessage.send", side_effect=OSError("down")):
        send_confirmation(lead, GUIDE)
    assert "Couldn't send the guide email" in caplog.text


def test_guide_email_is_tagged(lead):
    assert confirmation_email(lead, GUIDE).tags == ["guide-confirm"]


def test_guide_email_replies_to_the_reply_to_address(lead, settings):
    settings.REPLY_TO_EMAIL = "justin@japanlang.com"
    assert confirmation_email(lead, GUIDE).reply_to == ["justin@japanlang.com"]


def test_a_ticked_box_is_told_what_tips_are_coming():
    ticked = Lead.record("kai@example.com", GUIDE.slug, "", True, {})
    msg = confirmation_email(ticked, GUIDE)
    assert "few short ones over the next two weeks" in msg.body and "say yes on the download page" not in msg.body


def test_an_unticked_box_is_offered_the_download_page_yes(lead):
    body = confirmation_email(lead, GUIDE).body
    assert "say yes on the download page" in body and "over the next two weeks" not in body
