from django import template

from scheduling.zones import zone_name as friendly_zone_name, zone_time as zone_in_a_sentence

register = template.Library()


@register.filter
def zone_name(name):
    """{{ "Asia/Tokyo"|zone_name }} -> "Tokyo"; {{ "America/Los_Angeles"|zone_name }} -> "Pacific Time (US & Canada)"."""
    return friendly_zone_name(name) if name else ""


@register.filter
def zone_time(name):
    """{{ "Asia/Tokyo"|zone_time }} -> "Tokyo time"; Los Angeles -> "Pacific Time (US & Canada)", without "time" twice."""
    return zone_in_a_sentence(name) if name else ""
