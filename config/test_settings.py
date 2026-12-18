"""Settings for the test suite (pytest.ini points here): the real settings, made fast and self-contained.

Tests never touch a developer's database, Redis or real password hashing, so they run the
same on every machine and can run side by side in several processes (pytest -n auto).
"""

from config.settings import *  # noqa: F401,F403

# Each test process gets its own in-memory SQLite database, whatever DATABASE_URL says.
DATABASES = {"default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}}

# Per-process memory, never a shared Redis: tests clear the cache and must not clear each other's.
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}
CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}

# The real hasher is slow on purpose (about 0.15s a password); tests create and check hundreds.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
