import pytest


@pytest.fixture(autouse=True)
def _no_fuzz(settings):
    """Deterministic FSRS intervals: no random spread of due dates."""
    settings.FSRS_FUZZ = False
