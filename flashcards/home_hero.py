"""Which study buttons lead the home page.

One button, never a choice. With reviews due it says "Start today's cards" and runs the
reviews; the end of that session offers the new cards (flashcards/views.py). With nothing
due it goes straight to new cards, and Review shrinks to a line saying when cards come back
(flashcards/next_reviews.py): the reason to return tomorrow. With nothing new either, one
"Done for today" panel replaces two greyed-out tiles.
"""

from .models import CardState

BOTH, NEW_ONLY, DONE = "both", "new-only", "done"


class HomeHero:
    def __init__(self, student, summary: dict, forecast=None):
        self.student, self.summary, self.forecast = student, summary, forecast

    @property
    def layout(self) -> str:
        if self.summary["due"]:
            return BOTH
        return NEW_ONLY if self.summary["new"] else DONE

    @property
    def first_cards(self) -> bool:
        """No card started yet, not even in the free cards before sign-up."""
        return not CardState.objects.filter(student=self.student).exists()

    @property
    def plan(self) -> str:
        """What "Start today's cards" will do, in order (the title shows the counts): reviews
        first, then new cards straight after, from which decks."""
        steps = "Reviews first, then new cards" if self.summary["new"] else "Cards you've learned, due again"
        decks = self.summary["deck_count"]
        return f"{steps} · from your {decks} decks" if decks > 1 else steps

    @property
    def new_label(self) -> str:
        """Before any card is started, "Start your first cards"; after, the count."""
        if self.first_cards:
            return "Start your first cards"
        return f"Learn {_count(self.summary['new'], 'new card')}"

    @property
    def coming_up(self) -> str:
        """The "Coming up" tile's first line: when cards next come back after the ones due now."""
        hint = self.summary["review_hint"]
        if not self.summary["due"]:
            return hint[:1].upper() + hint[1:]  # nothing due now, so the hint's count is all future
        if self.forecast and self.forecast.total:
            return f"{_count(self.forecast.total, 'more review')} over the next 7 days"
        return "Nothing else coming up yet"

    @property
    def done_title(self) -> str:
        return "Add a deck to get started" if not self.summary["deck_count"] else "Done for today"


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'}"
