"""Settings every test starts from, whatever is in the developer's .env."""

import pytest


@pytest.fixture(autouse=True)
def _no_local_reply_to(settings):
    """A local REPLY_TO_EMAIL would change every email's reply-to; tests that need it set it."""
    settings.REPLY_TO_EMAIL = ""
