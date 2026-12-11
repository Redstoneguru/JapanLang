"""Time zones: the tutor's (a booking setting) and each student's or prospect's (from their browser).

Lessons are stored as exact moments (UTC), so changing a time zone never moves a
booked lesson. Weekly series remember the zone they were set up in, so their
future lessons don't move either. Open hours are clock times in the tutor's
current zone.
"""

from datetime import datetime
from functools import lru_cache
from zoneinfo import ZoneInfo, available_timezones

from django.conf import settings
from django.core.exceptions import ValidationError
from django.utils import timezone


@lru_cache(maxsize=1)
def all_zones() -> frozenset[str]:
    return frozenset(available_timezones())


def zone_choices() -> list[tuple[str, str]]:
    return [(name, name.replace("_", " ")) for name in sorted(all_zones())]


def clean_zone(name: str | None) -> str:
    """The name if it's a real IANA time zone (as browsers report), otherwise ""."""
    name = (name or "").strip()
    return name if name in all_zones() else ""


def default_zone() -> str:
    return clean_zone(settings.TIME_ZONE) or "UTC"


def zone(name: str | None) -> ZoneInfo:
    return ZoneInfo(clean_zone(name) or default_zone())


def in_zone(moment: datetime, name: str | None) -> datetime:
    return timezone.localtime(moment, zone(name))


def remember_zone(record, name: str | None) -> None:
    """Save a student's or prospect's time zone if the browser sent a valid one that's new."""
    name = clean_zone(name)
    if name and record is not None and getattr(record, "time_zone", None) != name:
        record.time_zone = name
        record.save(update_fields=["time_zone"])


def validate_zone(name: str) -> None:
    if not clean_zone(name):
        raise ValidationError(f"{name!r} isn't a time zone.")


def their_time(moment: datetime, theirs: str | None, mine: str | None) -> datetime | None:
    """The moment on their clock, or None if we don't know their zone or their clock matches mine."""
    if not clean_zone(theirs):
        return None
    local, own = in_zone(moment, theirs), in_zone(moment, mine)
    return None if local.utcoffset() == own.utcoffset() else local
