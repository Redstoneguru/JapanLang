"""The "Get a head start before your lesson" card on a booked trial's page.

Complete beginners are sent straight to the first cards of the default deck (Hiragana),
with a link to every deck in case they already know it. Anyone who told us they know some
kana or more goes to the deck picker instead. Visitors who are logged in already have
their decks, so they don't get the card.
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
        """The decks the button starts them on; none means "choose from the deck picker"."""
        if self._level() not in STARTS_FROM_SCRATCH:
            return []
        return list(Deck.objects.filter(is_library=True, is_default=True))

    def _level(self) -> str:
        prospect = self.lesson.prospect
        return prospect.level if prospect else ""
