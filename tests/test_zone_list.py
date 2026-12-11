"""The curated time zone list the tutor picks from, and friendly zone names on pages."""

from datetime import UTC, datetime
from zoneinfo import available_timezones

import pytest
from django.contrib.auth import get_user_model
from django.test import Client

from scheduling.forms import BookingSettingsForm
from scheduling.models import BookingSettings
from scheduling.zone_list import ALIASES, CURATED_ZONES
from scheduling.zones import canonical, utc_offset, zone_choices, zone_name

User = get_user_model()


def test_every_curated_zone_exists():
    zones = available_timezones()
    assert all(iana in zones for _, iana in CURATED_ZONES)
    assert all(old in zones and new in zones for old, new in ALIASES.items())


def test_each_zone_is_offered_once_with_all_its_names():
    choices = dict(zone_choices())
    assert len(choices) == len({iana for _, iana in CURATED_ZONES})
    assert choices["Asia/Tokyo"].endswith("Osaka, Sapporo, Tokyo")
    assert "US/Pacific" not in choices and "Japan" not in choices


def test_choices_run_west_to_east_with_offsets():
    labels = [label for _, label in zone_choices()]
    assert labels[0] == "(UTC-12:00) International Date Line West"
    offsets = [int(label[4:7]) * 60 + int(label[4] + label[8:10]) for label in labels]
    assert offsets == sorted(offsets)


def test_utc_offset_follows_daylight_saving():
    assert utc_offset("America/Los_Angeles", datetime(2027, 1, 15, tzinfo=UTC)) == "UTC-08:00"
    assert utc_offset("America/Los_Angeles", datetime(2027, 7, 15, tzinfo=UTC)) == "UTC-07:00"
    assert utc_offset("Asia/Kolkata", datetime(2027, 1, 15, tzinfo=UTC)) == "UTC+05:30"


@pytest.mark.parametrize("name, expected", [
    ("Asia/Tokyo", "Tokyo"),
    ("America/Los_Angeles", "Pacific Time (US & Canada)"),
    ("UTC", "UTC"),
    ("Asia/Calcutta", "Kolkata"),
    ("America/Indiana/Knox", "Indiana/Knox"),
    ("", ""),
])
def test_zone_name(settings, name, expected):
    settings.TIME_ZONE = "UTC"
    assert zone_name(name) == expected


def test_old_names_map_to_the_listed_zone():
    assert canonical("UTC") == "Etc/UTC" and canonical("Europe/Kiev") == "Europe/Kyiv"
    assert canonical("Asia/Tokyo") == "Asia/Tokyo" and canonical("Mars/Base") == ""


@pytest.mark.django_db
def test_a_setting_outside_the_list_is_kept():
    config = BookingSettings.load()
    config.time_zone = "America/Indiana/Knox"
    config.save()
    form = BookingSettingsForm(instance=config)
    assert "America/Indiana/Knox" in dict(form.fields["time_zone"].widget.choices)
    assert form.initial["time_zone"] == "America/Indiana/Knox"


@pytest.mark.django_db
def test_utc_setting_shows_as_the_listed_utc():
    config = BookingSettings.load()
    config.time_zone = "UTC"
    form = BookingSettingsForm(instance=config)
    assert form.initial["time_zone"] == "Etc/UTC"
    assert "UTC" not in dict(form.fields["time_zone"].widget.choices)


@pytest.mark.django_db
def test_settings_page_offers_friendly_names():
    tutor = User.objects.create_user("sensei", password="pw-12345-x", role="tutor")
    c = Client()
    c.force_login(tutor)
    page = c.get("/calendar/settings/").content.decode()
    assert "Pacific Time (US &amp; Canada)" in page and "US/Pacific" not in page
