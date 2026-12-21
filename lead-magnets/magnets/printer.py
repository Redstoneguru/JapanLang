"""Print a guide's HTML to PDF with headless Chromium (Playwright), save its cover as a
picture for the website, and optionally save a PNG of each page to check the layout."""

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

FONTS_READY = "document.fonts.ready.then(() => true)"
COVER_QUALITY = 82  # JPEG quality of the website's cover pictures
COVER_SCALE = 0.56  # about 445px wide: sharp at the site's largest cover (220px) on retina screens
CHROMIUM_ENV = "LEAD_MAGNET_CHROMIUM"  # path to a Chromium binary, if Playwright's own isn't installed


def launch(p):
    path = os.environ.get(CHROMIUM_ENV)
    return p.chromium.launch(executable_path=path) if path else p.chromium.launch()


def print_pdf(html: str, pdf_path: Path, preview_dir: Path | None = None) -> int:
    """Write the PDF and return how many pages it has."""
    with sync_playwright() as p:
        browser = launch(p)
        page = open_page(browser, html)
        page.pdf(path=str(pdf_path), prefer_css_page_size=True, print_background=True)
        count = save_previews(page, preview_dir) if preview_dir else page.locator(".page").count()
        browser.close()
    return count


def print_cover(html: str, cover_path: Path) -> None:
    """Save the first page as a small JPEG for the website."""
    with sync_playwright() as p:
        browser = launch(p)
        save_cover(open_page(browser, html, scale=COVER_SCALE), cover_path)
        browser.close()


def save_cover(page, cover_path: Path) -> None:
    cover_path.parent.mkdir(parents=True, exist_ok=True)
    cover = page.locator(".page").first
    cover.screenshot(path=str(cover_path), type="jpeg", quality=COVER_QUALITY)


def open_page(browser, html: str, scale: float = 2):
    page = browser.new_page(viewport={"width": 900, "height": 1300}, device_scale_factor=scale)
    page.set_content(html, wait_until="networkidle")
    page.evaluate(FONTS_READY)
    return page


def save_previews(page, folder: Path) -> int:
    folder.mkdir(parents=True, exist_ok=True)
    pages = page.locator(".page")
    for i in range(pages.count()):
        pages.nth(i).screenshot(path=str(folder / f"page-{i + 1:02d}.png"))
    return pages.count()
