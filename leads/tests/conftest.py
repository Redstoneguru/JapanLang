import pytest
from django.core.cache import cache


@pytest.fixture(autouse=True)
def clear_rate_limits():
    cache.clear()
    yield
    cache.clear()


@pytest.fixture
def pdf_dir(tmp_path, settings):
    """A folder with a fake PDF for every guide."""
    from leads.guides import GUIDES
    settings.LEAD_MAGNET_PDF_DIR = tmp_path
    for guide in GUIDES:
        (tmp_path / guide.filename).write_bytes(b"%PDF-1.4 fake")
    return tmp_path
