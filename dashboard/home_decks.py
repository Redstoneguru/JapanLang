"""The "My decks" box on the student home page: a few decks, so it stays as short as the boxes
beside it, and a link to the rest. Decks with reviews due come first, then the most recently studied."""

from django.db.models import Max, Q

from flashcards.services import deck_progress, enrolled_decks


class HomeDecks:
    SHOWN = 5

    def __init__(self, user):
        decks = enrolled_decks(user).annotate(
            last_studied=Max("cards__states__last_reviewed_at", filter=Q(cards__states__student=user)),
        ).order_by("enrollments__added_at")
        rows = [{"deck": d, "last_studied": d.last_studied, **deck_progress(d, user)} for d in decks]
        self.all = sorted(rows, key=self._priority)  # stable: ties keep the order they were added

    @staticmethod
    def _priority(row) -> tuple:
        last = row["last_studied"]
        return (not row["due"], last is None, -last.timestamp() if last else 0)

    @property
    def shown(self) -> list:
        return self.all[: self.SHOWN]

    @property
    def total(self) -> int:
        return len(self.all)

    @property
    def hidden(self) -> int:
        return max(0, self.total - self.SHOWN)
