"""The decks a visitor picks on /start/ before they have an account.

Kept only in their session: nothing is saved until they sign up or log in, and if
they leave, the picks expire with the session. Only library decks can be picked.
"""

from django.db.models import Case, IntegerField, Value, When

from flashcards.models import Deck, DeckEnrollment

SESSION_KEY = "picked_decks"
NEXT_AFTER_HIRAGANA = "Katakana"


def library_decks():
    return Deck.objects.filter(is_library=True)


def _comes_next_first():
    return Case(When(title=NEXT_AFTER_HIRAGANA, then=Value(0)), default=Value(1), output_field=IntegerField())


class DeckChoice:
    def __init__(self, request):
        self.session = request.session

    def save(self, deck_ids) -> list[int]:
        """Keeps the picked library decks (anything else is ignored). Returns the ids kept."""
        ids = list(library_decks().filter(pk__in=deck_ids).values_list("pk", flat=True))
        self.session[SESSION_KEY] = ids
        return ids

    def decks(self):
        """The picks in learning order: the default deck (Hiragana), then what comes after it
        (Katakana), then the rest by title. The free trial's cards come from the first."""
        picked = library_decks().filter(pk__in=self.session.get(SESSION_KEY, []))
        return picked.order_by("-is_default", _comes_next_first(), "title")

    def exists(self) -> bool:
        return bool(self.session.get(SESSION_KEY))

    def clear(self) -> None:
        self.session.pop(SESSION_KEY, None)

    def add_to(self, user) -> list[Deck]:
        """Adds the picks to an existing account (never removes anything), then forgets them."""
        decks = list(self.decks())
        for deck in decks:
            DeckEnrollment.enroll(user, deck)
        self.clear()
        return decks

    def start_new_account(self, user) -> list[Deck]:
        """A brand-new account gets exactly the picked decks: a default deck they didn't
        tick (Hiragana, added on creation) is taken out of My decks."""
        decks = self.add_to(user)
        if decks:
            DeckEnrollment.objects.filter(student=user).exclude(deck__in=decks).update(active=False)
        return decks
