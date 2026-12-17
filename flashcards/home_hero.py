"""Which study buttons lead the home page.

With reviews due, Review and New sit side by side. With nothing due, New is the one thing
to do, so it fills the space and Review shrinks to a line saying when cards come back
(flashcards/next_reviews.py): the reason to return tomorrow. With nothing new either, one
"Done for today" panel replaces two greyed-out tiles.
"""

from .models import CardState

BOTH, NEW_ONLY, DONE = "both", "new-only", "done"


class HomeHero:
    def __init__(self, student, summary: dict):
        self.student, self.summary = student, summary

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
    def new_label(self) -> str:
        """Before any card is started, "Start your first cards"; after, the count."""
        if self.first_cards:
            return "Start your first cards"
        count = self.summary["new"]
        return f"Learn {count} new card{'' if count == 1 else 's'}"

    @property
    def done_title(self) -> str:
        return "Add a deck to get started" if not self.summary["deck_count"] else "Done for today"
