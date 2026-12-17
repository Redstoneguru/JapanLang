"""{% marketing_consent form %}: the marketing tickbox, worded from leads/consent.py."""

from django import template

from leads.consent import BENEFIT, WAY_OUT

register = template.Library()


@register.inclusion_tag("_marketing_consent.html")
def marketing_consent(form):
    return {"form": form, "consent_benefit": BENEFIT, "consent_way_out": WAY_OUT}
