"""Spotting one person behind different spellings of an email, for the one-free-trial rule.

name+anything@x.com reaches name@x.com, and Gmail ignores dots and treats googlemail.com
as gmail.com, so these all count as the same address when deciding who has had a trial.
"""

from django.db.models import Q

GMAIL = {"gmail.com", "googlemail.com"}


def email_key(email: str) -> str:
    """The address that mail to `email` actually reaches, as one lowercase string."""
    local, _, domain = (email or "").strip().lower().partition("@")
    local = local.split("+", 1)[0]
    if domain in GMAIL:
        local, domain = local.replace(".", ""), "gmail.com"
    return f"{local}@{domain}"


def domain_filter(field: str, email: str) -> Q:
    """Rows whose `field` could be the same person: same domain (both Gmail domains for Gmail)."""
    domain = email_key(email).partition("@")[2]
    domains = GMAIL if domain == "gmail.com" else {domain}
    query = Q()
    for d in domains:
        query |= Q(**{f"{field}__iendswith": "@" + d})
    return query


def same_person_emails(values, email: str) -> list[str]:
    """The emails among `values` that reach the same inbox as `email`."""
    key = email_key(email)
    return [v for v in values if email_key(v) == key]
