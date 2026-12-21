"""The optional Turnstile bot check."""

from unittest import mock

import pytest
from django.test import RequestFactory

from config import bot_check
from accounts.templatetags.bot_check import bot_check as widget


def request(token=""):
    return RequestFactory().post("/", {bot_check.TOKEN_FIELD: token} if token else {})


@pytest.fixture
def on(settings):
    settings.TURNSTILE_SITE_KEY, settings.TURNSTILE_SECRET_KEY = "site", "secret"


def test_off_lets_everyone_through_and_shows_nothing(settings):
    settings.TURNSTILE_SITE_KEY = settings.TURNSTILE_SECRET_KEY = ""
    assert bot_check.passes(request()) and widget() == ""


def test_on_needs_a_token(on):
    assert not bot_check.passes(request())


def test_on_asks_cloudflare(on):
    with mock.patch.object(bot_check, "_ask_cloudflare", return_value=False) as ask:
        assert not bot_check.passes(request("tok"))
    ask.assert_called_once()


def test_cloudflare_down_lets_people_through(on):
    with mock.patch.object(bot_check, "_ask_cloudflare", side_effect=OSError):
        assert bot_check.passes(request("tok"))


def test_widget_carries_the_site_key(on):
    assert 'data-sitekey="site"' in widget()


def test_widget_always_shows_by_default(on):
    assert 'data-appearance="always"' in widget()


def test_quiet_widget_shows_only_when_cloudflare_needs_a_click(on):
    assert 'data-appearance="interaction-only"' in widget(quiet=True)
