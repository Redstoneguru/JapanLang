"""What the public pages show of the flashcard app: the library decks and a few demo cards."""

from django.db.models import Count, Q

from flashcards.models import Card, Deck

DEMO_SIZE = 4
FALLBACK = (("あ", "a"), ("か", "ka"), ("さ", "sa"), ("ね", "ne"))  # if the decks haven't been seeded


def library_decks():
    """Every premade deck with its number of active cards, the default (Hiragana) first."""
    active = Count("cards", filter=Q(cards__is_active=True))
    return Deck.objects.filter(is_library=True).annotate(card_count=active).order_by("-is_default", "category", "title")


def demo_cards(size: int = DEMO_SIZE) -> list[Card]:
    """The first few cards of the default deck, to flip on the home page."""
    deck = Deck.objects.filter(is_library=True, is_default=True).first()
    cards = list(deck.cards.filter(is_active=True)[:size]) if deck else []
    return cards or [Card(front=front, back=back) for front, back in FALLBACK[:size]]
