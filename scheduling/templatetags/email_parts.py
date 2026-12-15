"""Template filters for the email preview page."""

from django import template

from config.branded_email import html_part

register = template.Library()


@register.filter
def html_version(message) -> str:
    """The email's HTML part, as an email app would show it ("" if it has none)."""
    return html_part(message)
