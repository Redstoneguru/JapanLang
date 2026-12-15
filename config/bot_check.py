"""Optional Cloudflare Turnstile check on the public forms (trial booking, free guides, sign-up).

Off until TURNSTILE_SITE_KEY and TURNSTILE_SECRET_KEY are set. When on, the form shows
Cloudflare's widget, and the server asks Cloudflare whether its token is genuine. If
Cloudflare can't be reached, the form is allowed through (and logged) rather than
blocking real people.
"""

import json
import logging
import urllib.parse
import urllib.request

from django.conf import settings

from config.client_ip import client_ip

logger = logging.getLogger(__name__)
VERIFY_URL = "https://challenges.cloudflare.com/turnstile/v0/siteverify"
TOKEN_FIELD = "cf-turnstile-response"
FAILED = "Please complete the check that you're not a robot, then try again."


def is_on() -> bool:
    return bool(settings.TURNSTILE_SITE_KEY and settings.TURNSTILE_SECRET_KEY)


def _ask_cloudflare(token: str, ip: str) -> bool:
    data = urllib.parse.urlencode({"secret": settings.TURNSTILE_SECRET_KEY, "response": token, "remoteip": ip})
    with urllib.request.urlopen(VERIFY_URL, data=data.encode(), timeout=5) as response:  # noqa: S310 (fixed https URL)
        return bool(json.load(response).get("success"))


def passes(request) -> bool:
    """True when the check is off, or Cloudflare says this visitor is a person."""
    token = request.POST.get(TOKEN_FIELD, "")
    if not is_on():
        return True
    if not token:
        return False
    try:
        return _ask_cloudflare(token, client_ip(request))
    except Exception:  # Cloudflare down: let people through rather than lock everyone out
        logger.exception("Turnstile check couldn't reach Cloudflare")
        return True
