"""Settings every test starts from, whatever is in the developer's .env."""

import pytest


@pytest.fixture(autouse=True)
def _no_local_reply_to(settings):
    """A local REPLY_TO_EMAIL would change every email's reply-to; tests that need it set it."""
    settings.REPLY_TO_EMAIL = ""


@pytest.fixture(autouse=True)
def _fresh_cache():
    """Rate limits and email counters live in the cache; each test starts with none."""
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()
