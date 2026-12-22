"""What the public pages say about you: photo, hook, intro video, proof and prices.

EDIT ME: everything in TUTOR below is sample text, so you can see how the pages look.
Replace it with your own details, then set is_sample=False to hide the dashed
"Sample" notes on the pages. Never publish the sample testimonials as real ones.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Testimonial:
    quote: str
    name: str  # first name and initial is enough, with the student's permission
    detail: str  # e.g. "Student for 6 months"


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
            "Three months in, I read a whole chapter of Yotsuba without the dictionary. "
            "The lessons never feel like homework.",
            "Sam R.",
            "Student for 5 months",
        ),
        Testimonial(
            "I finally stopped freezing up when I try to speak.",
            "Priya K.",
            "Student for 1 year",
        ),
        Testimonial(
            "Flashcards between lessons made the kana stick in two weeks.",
            "Leo M.",
            "Beginner",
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
