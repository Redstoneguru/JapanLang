"""The PDF printer. Skipped where Playwright isn't installed."""

import pytest

pytest.importorskip("playwright")

from magnets import printer  # noqa: E402


class FakeChromium:
    def launch(self, **kwargs):
        return kwargs


class FakePlaywright:
    chromium = FakeChromium()


def test_launch_uses_default_browser(monkeypatch):
    monkeypatch.delenv("LEAD_MAGNET_CHROMIUM", raising=False)
    assert "executable_path" not in printer.launch(FakePlaywright())


def test_launch_uses_override_browser(monkeypatch):
    monkeypatch.setenv("LEAD_MAGNET_CHROMIUM", "/opt/chrome")
    assert printer.launch(FakePlaywright())["executable_path"] == "/opt/chrome"
