"""What the public pages show of the flashcard app: the library decks and a few demo cards."""

from django.db.models import Count, Q

from flashcards.models import Card, Deck

DEMO_SIZE = 4
DEMO_POOL = 10  # each deck's demo card is the shortest of its first few, so it fits a small tile
FALLBACK = (("あ", "a"), ("か", "ka"), ("さ", "sa"), ("ね", "ne"))  # if the decks haven't been seeded


def library_decks():
    """Every premade deck with its number of active cards, the default (Hiragana) first."""
    active = Count("cards", filter=Q(cards__is_active=True))
    return Deck.objects.filter(is_library=True).annotate(card_count=active).order_by("-is_default", "category", "title")


def demo_cards(size: int = DEMO_SIZE) -> list[Card]:
    """One card from each of the first few library decks (the default first), to flip on the
    home page: beginners and kana readers both see something for them."""
    picks = [card for card in map(_demo_card, library_decks()[:size]) if card]
    return picks or [Card(front=front, back=back) for front, back in FALLBACK[:size]]


def _demo_card(deck: Deck) -> Card | None:
    cards = list(deck.cards.filter(is_active=True)[:DEMO_POOL])
    return min(cards, key=lambda card: len(card.front)) if cards else None
