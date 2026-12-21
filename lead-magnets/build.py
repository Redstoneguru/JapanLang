"""Build the free PDF guides into lead-magnets/pdf/.

    python3 lead-magnets/build.py                       # every guide
    python3 lead-magnets/build.py manga-sound-effects   # just one
    python3 lead-magnets/build.py --previews /tmp/prev  # also save a PNG of each page

Each build also saves the guide's cover to static/img/guides/<slug>.jpg, the picture
the website's guide pages show.

Needs Django and Playwright (pip install playwright && playwright install chromium).
Fonts load from Google Fonts, so it needs an internet connection.
"""

import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from magnets.guides import GUIDES, find  # noqa: E402
from magnets.render import render  # noqa: E402

OUT = HERE / "pdf"
COVERS = HERE.parent / "static" / "img" / "guides"


def parse(argv):
    parser = argparse.ArgumentParser(description="Build the lead-magnet PDFs.")
    parser.add_argument("slugs", nargs="*", help="guides to build (default: all)")
    parser.add_argument("--previews", type=Path, help="folder for a PNG of each page")
    return parser.parse_args(argv)


def build(guide, previews: Path | None) -> None:
    from magnets.printer import print_cover, print_pdf
    html = render(guide)
    folder = previews / guide.slug if previews else None
    pages = print_pdf(html, OUT / f"{guide.slug}.pdf", folder)
    print_cover(html, COVERS / f"{guide.slug}.jpg")
    print(f"{guide.slug}.pdf: {pages} pages, cover saved")


def main(argv=None) -> None:
    args = parse(argv)
    OUT.mkdir(exist_ok=True)
    for guide in [find(s) for s in args.slugs] or GUIDES:
        build(guide, args.previews)


if __name__ == "__main__":
    main()
