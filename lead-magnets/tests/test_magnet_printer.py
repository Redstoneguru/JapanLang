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


class FakeLocator:
    def __init__(self):
        self.shots = []
        self.first = self

    def screenshot(self, **kwargs):
        self.shots.append(kwargs)


class FakePage:
    def __init__(self):
        self.pages = FakeLocator()

    def locator(self, selector):
        assert selector == ".page"
        return self.pages


def test_save_cover_writes_a_jpeg_of_the_first_page(tmp_path):
    page, path = FakePage(), tmp_path / "covers" / "guide.jpg"
    printer.save_cover(page, path)
    shot = page.pages.shots[0]
    assert shot["path"] == str(path) and shot["type"] == "jpeg"
    assert path.parent.is_dir()
