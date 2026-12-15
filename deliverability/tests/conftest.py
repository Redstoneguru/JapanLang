import base64

import pytest

SECRET = "postmark:hook-pass"


@pytest.fixture
def webhook_secret(settings):
    settings.ANYMAIL = {"WEBHOOK_SECRET": SECRET}
    return SECRET


def basic_auth(secret: str) -> dict:
    return {"HTTP_AUTHORIZATION": "Basic " + base64.b64encode(secret.encode()).decode()}


def postmark_bounce(**overrides) -> dict:
    """A bounce webhook body as Postmark sends it."""
    body = {"RecordType": "Bounce", "ID": 4323372036854775807, "Type": "HardBounce", "TypeCode": 1,
            "MessageID": "883953f4-6105-42a2-a16a-77a8eac79483", "Email": "Kai@Example.com",
            "Description": "The server was unable to deliver your message (ex: unknown user, mailbox not found).",
            "Details": "550 5.1.1 No such user", "BouncedAt": "2026-12-14T16:09:19Z", "Tag": "reminder",
            "MessageStream": "japanlang-transactional"}
    return {**body, **overrides}


def postmark_complaint(**overrides) -> dict:
    return postmark_bounce(RecordType="SpamComplaint", Type="SpamComplaint", TypeCode=512, ID=99,
                           Description="The subscriber explicitly marked this message as spam.", **overrides)
