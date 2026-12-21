"""Production refuses to start when email links would point somewhere unusable."""

import pytest

from config.site_url_check import check_site_url, site_url_problem


@pytest.mark.parametrize("url", ["https://japanlang.com", "https://www.japanlang.com/"])
def test_a_public_https_address_is_fine(url):
    assert site_url_problem(url) is None


@pytest.mark.parametrize("url", ["http://localhost:8000", "https://localhost:8000", "https://127.0.0.1",
                                 "http://japanlang.com", "", "japanlang.com"])
def test_local_plain_http_or_missing_addresses_are_refused(url):
    assert site_url_problem(url)


def test_production_with_the_localhost_default_fails_the_check(settings):
    settings.DEBUG, settings.SITE_URL = False, "http://localhost:8000"
    assert [e.id for e in check_site_url()] == ["japanlang.E001"]


def test_local_development_may_use_localhost(settings):
    settings.DEBUG, settings.SITE_URL = True, "http://localhost:8000"
    assert check_site_url() == []


def test_production_with_the_real_address_passes(settings):
    settings.DEBUG, settings.SITE_URL = False, "https://japanlang.com"
    assert check_site_url() == []
