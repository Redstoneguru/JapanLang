"""What the public pages say about you: photo, hook, intro video, proof and prices.

Edit TUTOR below. Set is_sample=True only while trying out made-up details: it labels them
with dashed "Sample" notes. Testimonials must be real students' words, with their permission.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Testimonial:
    quote: str
    name: str  # first name and initial is enough, with the student's permission
    detail: str  # e.g. "Student for 6 months"
    highlight: str = ""  # words from the quote to stand out; a blank line in the quote starts a new paragraph

    def paragraphs(self) -> list[tuple[str, str, str]]:
        """Each paragraph as (before, highlight, after); the highlight is empty where it doesn't appear."""
        return [self._split(text) for text in self.quote.split("\n\n")]

    def _split(self, text: str) -> tuple[str, str, str]:
        if not self.highlight or self.highlight not in text:
            return (text, "", "")
        before, _, after = text.partition(self.highlight)
        return (before, self.highlight, after)


@dataclass(frozen=True)
class Plan:
    name: str
    price: str  # as it should appear, with the currency: "$30"
    per: str  # e.g. "per lesson"
    details: tuple[str, ...]
    featured: bool = False  # the one to highlight as the best choice


@dataclass(frozen=True)
class TutorProfile:
    name: str
    headline: str
    photo: str = (
        ""  # a path under static/, e.g. "img/tutor.jpg"; empty shows 先生 in a circle
    )
    video_url: str = (
        ""  # an embed link, e.g. "https://www.youtube.com/embed/<id>"; empty hides it
    )
    credentials: tuple[
        str, ...
    ] = ()  # short facts shown under your name, e.g. "🎌 6 years in Japan"
    hook: str = ""  # one line in your own voice, under your headline on every page
    footnote: str = (
        ""  # explains a credential marked with *, at the bottom of the home page
    )
    testimonials: tuple[Testimonial, ...] = ()
    plans: tuple[Plan, ...] = field(default=())
    is_sample: bool = False

    @property
    def first_name(self) -> str:
        return self.name.split()[0] if self.name.strip() else ""

    @property
    def featured_testimonial(self) -> Testimonial | None:
        """The first testimonial, shown next to the trial steps."""
        return self.testimonials[0] if self.testimonials else None

    @property
    def other_testimonials(self) -> tuple[Testimonial, ...]:
        return self.testimonials[1:]


TUTOR = TutorProfile(
    name="Justin",
    headline="One-to-one Japanese lessons online, any level",
    photo="img/tutor.jpg",
    credentials=("JLPT N1*", "200+ lessons taught", "50+ Japanese novels read"),
    hook="I went from zero to fluent. I'll teach you everything.",
    footnote=(
        "I haven't actually taken any JLPT test, but I have read over 50 novels in Japanese "
        "and have several friendships with Japanese people who don't speak English. I could pass "
        "the N1 without too much effort, I just haven't had a strong reason to do it."
    ),
    testimonials=(
        Testimonial(
            # Rick's own words, trimmed (… marks the cut). Reword only with his OK.
            "I have been studying Japanese on-and-off for about five years and was struggling to stay motivated.\n\n"
            "Since starting with Justin a few months ago, … I’m more excited than ever to learn the language.",
            "Rick",
            "Studying with Justin for a few months",
            highlight="I’m more excited than ever to learn the language.",
        ),
    ),
    plans=(
        Plan(
            "One lesson",
            "$50",
            "per 60 minutes",
            (
                "Pay as you go",
                "Lesson notes after every class",
                "Flashcards set for you",
            ),
        ),
        Plan(
            "4-lesson pack",
            "$180",
            "for 4 × 60-minute lessons",
            ("Save $20", "Use within a year", "Lesson notes and flashcards"),
            featured=True,
        ),
    ),
    is_sample=False,
)
