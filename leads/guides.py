"""The free PDF guides offered on the public pages.

The PDFs themselves are built by lead-magnets/build.py into LEAD_MAGNET_PDF_DIR, with
a picture of each cover in static/img/guides/. Each slug here must match one of those
files (<slug>.pdf and <slug>.jpg).
"""

from dataclasses import dataclass
from pathlib import Path

from django.conf import settings
from django.http import Http404


@dataclass(frozen=True)
class Guide:
    slug: str
    title: str
    tagline: str
    cover_word: str  # big Japanese word on the page's cover card
    inside: tuple[str, ...]  # three short points, shown just above the email box
    trial_hook: str  # the PDF's last-page headline, repeated on the "what's next" page
    trial_items: tuple[str, ...]
    pages: int = 10

    @property
    def pdf_path(self) -> Path:
        return Path(settings.LEAD_MAGNET_PDF_DIR) / f"{self.slug}.pdf"

    @property
    def filename(self) -> str:
        return f"{self.slug}.pdf"

    @property
    def cover(self) -> str:
        """The PDF's cover page as a picture, saved by lead-magnets/build.py (a static path)."""
        return f"img/guides/{self.slug}.jpg"


GUIDES = (
    Guide(
        "learn-hiragana", "Learn Hiragana in 7 Days",
        "Every hiragana with a memory trick, and a plan to read them all by next week.", "ひらがな",
        ("All 46 hiragana, each with a memory trick",
         "The lookalikes everyone mixes up",
         "A 7-day plan, ending with real words"),
        "You can read hiragana. Ready to say it out loud?",
        ("Check your reading and fix any tricky kana", "Say your first Japanese sentences out loud",
         "Make a plan for katakana and your first 100 words"),
    ),
    Guide(
        "manga-sound-effects", "Manga Sound Effects Decoded",
        "The 50 sound effects you see on every page, and what they really mean.", "ドキドキ",
        ("50 sound effects, sorted into 6 groups",
         "4 patterns to decode new ones",
         "A quick quiz to test yourself"),
        "You can read the sound effects. Ready for the speech bubbles?",
        ("Find out where you are now", "Read a real line of manga-style dialogue together",
         "Make a plan to get you reading manga in Japanese"),
    ),
    Guide(
        "manga-vs-real-japanese", "Manga Japanese vs. Real Japanese",
        "How characters talk, and why you shouldn't copy them.", "拙者",
        ("Every way to say \"I\" and \"you\", and which are safe",
         "When -kun, -chan and -sama are rude",
         "Manga lines rewritten as real speech"),
        "Manga teaches you to understand Japanese. A tutor teaches you to speak it.",
        ("Find out where you are now", "Practise saying things the way real people do, politely and naturally",
         "Make a plan that uses the manga you love to get you there faster"),
    ),
    Guide(
        "top-100-manga-words", "The 100 Most Common Words in Manga",
        "Learn these first and you'll recognise words on every page.", "大丈夫",
        ("The 100 most frequent words, grouped to learn fast",
         "Example lines from manga-style dialogue",
         "Words that sound odd outside manga"),
        "You know the words. Now put them into sentences.",
        ("Check which of these 100 words you've got down", "Read a real manga-style line together, word by word",
         "Make a plan to get you reading manga in Japanese"),
    ),
)


def find_guide(slug: str) -> Guide:
    """The guide with this slug, or a 404 page."""
    for guide in GUIDES:
        if guide.slug == slug:
            return guide
    raise Http404("No such guide")
