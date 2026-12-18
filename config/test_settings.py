"""Settings for the test suite (pytest.ini points here): the real settings, made fast and self-contained.

Tests never touch a developer's database, Redis or real password hashing, so they run the
same on every machine and can run side by side in several processes (pytest -n auto).
"""

import os

# Tests run as a local development server would, with or without a .env file.
os.environ.setdefault("DJANGO_DEBUG", "true")

from config.settings import *  # noqa: E402,F401,F403

# Each test process gets its own in-memory SQLite database, whatever DATABASE_URL says.
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}

# Per-process memory, never a shared Redis: tests clear the cache and must not clear each other's.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}

# The real hasher is slow on purpose (about 0.15s a password); tests create and check hundreds.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# The bot check stays off whatever .env says: with real Turnstile keys every form post would fail
# (and ask Cloudflare). config/tests/test_bot_check.py turns it on with test keys where it needs it.
TURNSTILE_SITE_KEY = TURNSTILE_SECRET_KEY = ""
