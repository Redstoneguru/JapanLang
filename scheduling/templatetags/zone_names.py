from django import template

from scheduling.zones import zone_name as friendly_zone_name

register = template.Library()


@register.filter
def zone_name(name):
    """{{ "Asia/Tokyo"|zone_name }} -> "Osaka, Sapporo, Tokyo"."""
    return friendly_zone_name(name) if name else ""
