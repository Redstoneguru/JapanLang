"""{% bot_check %}: Cloudflare's Turnstile widget inside a form, when it's turned on (config/bot_check.py)."""

from django import template
from django.conf import settings
from django.utils.html import format_html

from config.bot_check import is_on

register = template.Library()
SCRIPT = "https://challenges.cloudflare.com/turnstile/v0/api.js"


@register.simple_tag
def bot_check(quiet=False):
    """quiet=True: the widget takes no space unless Cloudflare needs the visitor to click it."""
    if not is_on():
        return ""
    appearance = "interaction-only" if quiet else "always"
    return format_html('<div class="cf-turnstile" data-sitekey="{}" data-appearance="{}"></div><script src="{}" async defer></script>',
                       settings.TURNSTILE_SITE_KEY, appearance, SCRIPT)
