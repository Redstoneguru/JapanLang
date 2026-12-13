"""What actually goes to Postmark's API: the chosen stream, the email's tag, no tracking."""

import json
from unittest.mock import MagicMock, patch

import pytest
from django.core.mail import EmailMessage

from config.email_config import mailers
from config.mail import tagged

ENV = {"POSTMARK_SERVER_TOKEN": "server-token", "POSTMARK_MESSAGE_STREAM": "japanlang-transactional"}


@pytest.fixture
def postmark(settings):
    """Sends through the real Postmark mailer, with Postmark's API faked."""
    settings.MAILERS = mailers(ENV)
    reply = MagicMock(status_code=200)
    reply.json.return_value = {"To": "mia@example.com", "MessageID": "abc", "ErrorCode": 0, "Message": "OK"}
    with patch("requests.Session.request", return_value=reply) as request:
        yield request


def sent(request) -> dict:
    return json.loads(request.call_args.kwargs["data"])


def test_a_tagged_email_goes_to_the_named_stream_untracked(postmark):
    tagged(EmailMessage("Reminder", "See you soon", "lessons@japanlang.com", ["mia@example.com"]), "reminder").send()
    payload = sent(postmark)
    assert payload["MessageStream"] == "japanlang-transactional" and payload["Tag"] == "reminder"
    assert payload["TrackOpens"] is False and payload["TrackLinks"] == "None"


def test_the_server_token_is_sent_as_postmarks_header(postmark):
    EmailMessage("Hi", "Body", "lessons@japanlang.com", ["mia@example.com"]).send()
    assert postmark.call_args.kwargs["headers"]["X-Postmark-Server-Token"] == "server-token"
