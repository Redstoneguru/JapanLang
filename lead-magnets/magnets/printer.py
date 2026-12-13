"""Print a guide's HTML to PDF with headless Chromium (Playwright), and optionally save
a PNG of each page to check the layout."""

import os
from pathlib import Path

from playwright.sync_api import sync_playwright

FONTS_READY = "document.fonts.ready.then(() => true)"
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


def open_page(browser, html: str):
    page = browser.new_page(viewport={"width": 900, "height": 1300}, device_scale_factor=2)
    page.set_content(html, wait_until="networkidle")
    page.evaluate(FONTS_READY)
    return page


def save_previews(page, folder: Path) -> int:
    folder.mkdir(parents=True, exist_ok=True)
    pages = page.locator(".page")
    for i in range(pages.count()):
        pages.nth(i).screenshot(path=str(folder / f"page-{i + 1:02d}.png"))
    return pages.count()
