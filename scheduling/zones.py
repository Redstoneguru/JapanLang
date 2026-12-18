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

from .zone_list import ALIASES, CURATED_ZONES


@lru_cache(maxsize=1)
def all_zones() -> frozenset[str]:
    return frozenset(available_timezones())


@lru_cache(maxsize=1)
def _names_by_zone() -> dict[str, list[str]]:
    """Each curated zone with all its friendly names, e.g. Asia/Tokyo: Osaka, Sapporo, Tokyo."""
    names = {}
    for name, iana in CURATED_ZONES:
        names.setdefault(iana, []).append(name)
    return names


def canonical(name: str | None) -> str:
    """The zone as the curated list names it (UTC -> Etc/UTC, Asia/Calcutta -> Asia/Kolkata)."""
    name = clean_zone(name)
    return ALIASES.get(name, name)


def zone_name(name: str | None) -> str:
    """A zone's short name for pages and emails: its friendly name if it has just one
    ('Pacific Time (US & Canada)'), otherwise its city ('Tokyo' for Asia/Tokyo)."""
    name = canonical(name)
    names = _names_by_zone().get(name, [])
    return names[0] if len(names) == 1 else name.split("/", 1)[-1].replace("_", " ")


def zone_time(name: str | None) -> str:
    """The zone as "… time" for a sentence: 'Tokyo time', but 'Pacific Time (US & Canada)'
    as it is, never 'Pacific Time (US & Canada) time'."""
    short = zone_name(name)
    return short if "Time" in short else f"{short} time"


def _choice_name(name: str) -> str:
    """For the picker: every friendly name ('Osaka, Sapporo, Tokyo'), so people find their city."""
    return ", ".join(_names_by_zone().get(name, [])) or name.replace("_", " ")


def utc_offset(name: str | None, when: datetime | None = None) -> str:
    """The zone's offset at `when` (default now), e.g. 'UTC+09:00'."""
    minutes = int(in_zone(when or timezone.now(), name).utcoffset().total_seconds() // 60)
    sign = "+" if minutes >= 0 else "-"
    return f"UTC{sign}{abs(minutes) // 60:02d}:{abs(minutes) % 60:02d}"


def zone_choices(current: str | None = None) -> list[tuple[str, str]]:
    """The curated zones, west to east by today's offset, each once. A current setting that
    isn't in the list is kept as an option so saving the form doesn't change it."""
    zones = list(_names_by_zone())
    current = canonical(current)
    if current and current not in zones:
        zones.append(current)
    now = timezone.now()
    zones.sort(key=lambda z: (in_zone(now, z).utcoffset(), _choice_name(z)))
    return [(z, f"({utc_offset(z, now)}) {_choice_name(z)}") for z in zones]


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
