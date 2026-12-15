"""The guides that can be built, each a template plus its content."""

from dataclasses import dataclass, field

from .brand import BRAND
from .content import kana, role, sfx, words


@dataclass(frozen=True)
class Guide:
    slug: str
    title: str
    template: str
    content: dict = field(default_factory=dict)

    def context(self) -> dict:
        return {"brand": BRAND, "title": self.title, "next_url": self.next_url, **self.content}

    @property
    def next_url(self) -> str:
        """The site's "what's next" page for this guide (leads app), linked from the last page."""
        return f"{BRAND['site']}/free/{self.slug}/next"


GUIDES = [
    Guide("learn-hiragana", "Learn Hiragana in 7 Days", "hiragana.html", kana.CONTENT),
    Guide("manga-sound-effects", "Manga Sound Effects Decoded", "sfx.html", sfx.CONTENT),
    Guide("manga-vs-real-japanese", "Manga Japanese vs. Real Japanese", "role.html", role.CONTENT),
    Guide("top-100-manga-words", "The 100 Most Common Words in Manga", "words.html", words.CONTENT),
]


def find(slug: str) -> Guide:
    for guide in GUIDES:
        if guide.slug == slug:
            return guide
    raise KeyError(f"No guide called {slug!r}. Choose from: {', '.join(g.slug for g in GUIDES)}")
