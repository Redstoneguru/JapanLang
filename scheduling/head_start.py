"""The "Get a head start before your lesson" card on a booked trial's page.

Two buttons: "Start learning" goes straight to the first cards of the default deck
(Hiragana), and "See all decks" opens the deck picker. Which one is the primary button
depends on the level they gave when booking: complete beginners (or no answer) start
learning; anyone who knows some kana or more sees all decks. Visitors who are logged in
already have their decks, so they don't get the card.
"""

from flashcards.models import Deck

from .models import Lesson, Prospect

STARTS_FROM_SCRATCH = {"", Prospect.Level.NONE}


class HeadStart:
    def __init__(self, request, lesson: Lesson):
        self.request, self.lesson = request, lesson

    @property
    def shown(self) -> bool:
        return self.lesson.is_scheduled and not self.request.user.is_authenticated

    @property
    def decks(self) -> list[Deck]:
        """The decks "Start learning" starts them on; none means only "See all decks" shows."""
        return list(Deck.objects.filter(is_library=True, is_default=True))

    @property
    def start_learning_first(self) -> bool:
        """Whether "Start learning" is the primary button (otherwise "See all decks" is)."""
        return self._level() in STARTS_FROM_SCRATCH

    def _level(self) -> str:
        prospect = self.lesson.prospect
        return prospect.level if prospect else ""
