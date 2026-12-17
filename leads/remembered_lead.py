"""Remember, in this browser, a free guide its owner confirmed from the emailed link, so
the next guide needs no second form or email, and sign-up can fill in their name and email.

The cookie holds the lead's private token, signed so it can't be edited. It is set only by
the confirmation link (leads/views.confirm), so only a browser that opened a link sent to
that inbox gets it. Logging out forgets it (accounts/logout.py), as with the free trial.
"""

import uuid
from datetime import timedelta

from django.conf import settings

from .models import Lead

COOKIE = "my_guides"
SALT = "leads.my-guides"
KEEP_FOR = timedelta(days=180)


def remember_lead(response, lead: Lead) -> None:
    response.set_signed_cookie(
        COOKIE, str(lead.token), salt=SALT, max_age=int(KEEP_FOR.total_seconds()),
        httponly=True, samesite="Lax", secure=settings.SESSION_COOKIE_SECURE,
    )


def forget_lead(response) -> None:
    response.delete_cookie(COOKIE, samesite="Lax")


def remembered_lead(request) -> Lead | None:
    """The confirmed guide lead this browser remembers, if it still exists."""
    try:
        token = uuid.UUID(request.get_signed_cookie(COOKIE, default="", salt=SALT))
    except ValueError:
        return None
    return Lead.objects.filter(token=token, confirmed_at__isnull=False).exclude(guide=Lead.APP_SIGNUP).first()
