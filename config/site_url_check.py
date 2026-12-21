"""A system check that stops a production server from emailing links to localhost.

Every email builds its links from SITE_URL. With DEBUG off (production) it must be a public
https address; the web container runs `migrate` on start, which runs this check and refuses to go on."""

from urllib.parse import urlsplit

from django.conf import settings
from django.core.checks import Error, register

LOCAL_HOSTS = {"localhost", "127.0.0.1", "0.0.0.0", "::1"}


def site_url_problem(site_url: str) -> str | None:
    """Why `site_url` can't be used for links in production emails, or None if it's fine."""
    parts = urlsplit(site_url or "")
    if parts.scheme != "https":
        return f"SITE_URL must start with https:// in production (it is {site_url!r})."
    if (parts.hostname or "") in LOCAL_HOSTS or parts.hostname is None:
        return f"SITE_URL points at this machine ({site_url!r}): email links wouldn't work."
    return None


@register()
def check_site_url(app_configs=None, **kwargs):
    problem = None if settings.DEBUG else site_url_problem(settings.SITE_URL)
    hint = "Set SITE_URL=https://japanlang.com in the server's .env."
    return [Error(problem, hint=hint, id="japanlang.E001")] if problem else []
