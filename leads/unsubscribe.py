"""Unsubscribing from the follow-up emails: the signed link in every email's footer, and
the one-click header email apps use for their own "Unsubscribe" button (RFC 8058).

The link never runs out, and works for every spelling of the address (email_keys.py):
unsubscribing withdraws the email consent on all of that person's guides and ends
their follow-up emails. Lesson and trial emails aren't affected.
"""

from django.core import signing
from django.urls import reverse
from django.utils import timezone

from scheduling.email_keys import email_key, same_inbox
from scheduling.feed import site_url

from .models import FollowUp, Lead

SALT = "leads.unsubscribe"


def unsubscribe_url(email: str) -> str:
    code = signing.dumps(email_key(email), salt=SALT)
    return site_url(reverse("unsubscribe", args=[code]))


def email_for_code(code: str) -> str | None:
    """The address behind a genuine link, or None for a made-up or changed one."""
    try:
        return signing.loads(code, salt=SALT)
    except signing.BadSignature:
        return None


def headers(url: str) -> dict:
    """The headers that let Gmail, Yahoo and Apple Mail show their own Unsubscribe button."""
    return {"List-Unsubscribe": f"<{url}>", "List-Unsubscribe-Post": "List-Unsubscribe=One-Click"}


def unsubscribe(email: str) -> None:
    """No more marketing email to this person, on any guide, and no ticked box waiting."""
    same_inbox(Lead.objects.all(), email).update(marketing_consent=False, consent_pending=False)
    progress, _ = FollowUp.objects.get_or_create(email_key=email_key(email))
    if not progress.has_ended:
        progress.end(FollowUp.Ending.UNSUBSCRIBED, timezone.now())


def is_subscribed(email: str) -> bool:
    return same_inbox(Lead.objects.filter(marketing_consent=True), email).exists()
