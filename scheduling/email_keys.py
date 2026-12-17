"""Spotting one person behind different spellings of an email: the one-free-trial rule,
the nudges, and linking trial bookings and guide requests to an account (accounts/identity.py).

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


def same_inbox(queryset, email: str, field: str = "email"):
    """The rows of `queryset` whose `field` reaches the same inbox as `email`. The one rule
    every lookup by email uses, so the trial rules, nudges and account links agree."""
    if not email:
        return queryset.none()
    key = email_key(email)
    rows = queryset.filter(domain_filter(field, email)).values_list("pk", field)
    return queryset.filter(pk__in=[pk for pk, value in rows if email_key(value) == key])


def reaches_same_inbox(first: str, second: str) -> bool:
    """Both addresses reach one inbox (blank never matches)."""
    return bool(first and second) and email_key(first) == email_key(second)
