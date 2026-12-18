"""The suite runs on its own fast, isolated settings (config/test_settings.py)."""

from django.conf import settings
from django.contrib.auth.hashers import get_hasher
from django.db import connection


def test_passwords_use_the_fast_hasher():
    assert get_hasher().algorithm == "md5"


def test_the_database_is_in_memory_sqlite(db):
    assert connection.vendor == "sqlite" and connection.creation.is_in_memory_db(connection.settings_dict["NAME"])


def test_the_cache_and_channels_stay_in_this_process():
    assert settings.CACHES["default"]["BACKEND"].endswith("LocMemCache")
    assert settings.CHANNEL_LAYERS["default"]["BACKEND"].endswith("InMemoryChannelLayer")


def test_the_bot_check_is_off_even_with_keys_in_the_developers_env():
    assert settings.TURNSTILE_SITE_KEY == settings.TURNSTILE_SECRET_KEY == ""
