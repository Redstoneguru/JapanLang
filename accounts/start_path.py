"""Step 1 of "Start free": one question, "Have you learned hiragana yet?"

Brand new: straight into the first cards of the default deck (Hiragana). Already reads some kana: the deck picker, with what most people
learn next (Katakana) ticked in place of Hiragana. Kept in the session, like the picks.
"""

from django.urls import reverse

from leads.models import FunnelCount

from .deck_choice import DeckChoice, library_decks

NEW, KANA = "new", "kana"
NEXT_AFTER_HIRAGANA = "Katakana"


def default_decks():
    return library_decks().filter(is_default=True)


def next_decks():
    """The decks ticked for someone who already reads some kana."""
    return library_decks().filter(title=NEXT_AFTER_HIRAGANA)


def kana_reader_order(decks) -> list:
    """The picker's decks for someone who reads some kana: what comes next (Katakana) first,
    the beginner's default (Hiragana) last, the rest in between as they were."""
    return sorted(decks, key=lambda d: (d.title != NEXT_AFTER_HIRAGANA, d.is_default))


class StartPath:
    def __init__(self, request):
        self.request = request

    def take(self, answer: str) -> str:
        """Records their answer and returns where it leads."""
        if answer == KANA:
            FunnelCount.add(FunnelCount.Event.STARTED_KNOWING_KANA)
            return reverse("deck_picker") + "?knows=kana"
        return self._start_from_scratch()

    def _start_from_scratch(self) -> str:
        FunnelCount.add(FunnelCount.Event.STARTED_NEW)
        if DeckChoice(self.request).save([d.pk for d in default_decks()]):
            FunnelCount.add(FunnelCount.Event.PICKED_DECKS)
            return reverse("study_preview")
        return reverse("deck_picker")
