"""Every email the site sends, in two matching parts: plain text and an on-brand HTML version.

Each email is a pair of templates with the same name, e.g. `scheduling/emails/attendee.txt`
and `scheduling/emails/attendee.html`. The HTML ones extend `emails/base.html`, which holds
the JapanLang look (washi paper, sumi ink, vermilion accent). Email apps show the HTML part;
the plain text is there for apps that can't, and helps the email get past spam filters.
"""

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

BRAND_NAME = "JapanLang"
TAGLINE = "One-to-one Japanese lessons, free flashcards and guides"


def brand_context() -> dict:
    """What the shared header, signature and footer need."""
    return {"brand_name": BRAND_NAME, "tagline": TAGLINE, "site_url": settings.SITE_URL.rstrip("/"),
            "site_host": settings.SITE_URL.split("://")[-1].rstrip("/")}


class BrandedEmail:
    """One email built from `<template>.txt` and `<template>.html` with the same context."""

    def __init__(self, template: str, context: dict):
        self.template = template.removesuffix(".txt").removesuffix(".html")
        self.context = brand_context() | context

    def text(self) -> str:
        return render_to_string(self.template + ".txt", self.context)

    def html(self, subject: str = "") -> str:
        return render_to_string(self.template + ".html", self.context | {"subject": subject})

    def message(self, subject: str, to: list[str], reply_to=None, from_email=None) -> EmailMultiAlternatives:
        """The email, ready to send: the plain text as its body, the HTML as its alternative."""
        sender = from_email or settings.DEFAULT_FROM_EMAIL
        msg = EmailMultiAlternatives(subject, self.text(), sender, to, reply_to=reply_to)
        msg.attach_alternative(self.html(subject), "text/html")
        return msg


def html_part(message) -> str:
    """The HTML version of a sent or built email, or "" if it has none."""
    for content, mimetype in getattr(message, "alternatives", []):
        if mimetype == "text/html":
            return content
    return ""
