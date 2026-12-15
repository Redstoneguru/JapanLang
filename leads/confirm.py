"""The signed link in the confirmation email. Only the inbox owner gets it."""

from datetime import timedelta

from django.core import signing
from django.urls import reverse

from scheduling.feed import site_url

from .models import Lead

SALT = "leads.confirm"
LINK_WORKS_FOR = timedelta(days=7)


def confirm_url(lead: Lead) -> str:
    code = signing.dumps(str(lead.token), salt=SALT)
    return site_url(reverse("lead_confirm", args=[code]))


def expired_lead(code: str) -> Lead | None:
    """The lead behind a genuine link that's too old (so the page can say what it was for)."""
    try:
        signing.loads(code, salt=SALT, max_age=LINK_WORKS_FOR)
    except signing.SignatureExpired:
        return Lead.objects.filter(token=signing.loads(code, salt=SALT)).first()
    except signing.BadSignature:
        pass
    return None


def lead_for_code(code: str) -> Lead | None:
    """The lead a confirmation code is for, or None if the code is wrong or too old."""
    try:
        token = signing.loads(code, salt=SALT, max_age=LINK_WORKS_FOR)
    except signing.BadSignature:
        return None
    return Lead.objects.filter(token=token).first()
