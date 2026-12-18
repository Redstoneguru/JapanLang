"""Saving a deck's whole card list from the editor (PUT /api/decks/<id>/cards/).

Rows with an id of this deck update that card, rows without one are new cards, and cards
missing from the list are removed. A removed card that anyone has studied or written a note
on is only deactivated, so its review history and notes stay; one nobody has touched is
deleted, so saving again and again can't pile up rows.
"""

from django.db import transaction
from django.db.models import Exists, OuterRef

from .models import Card, CardNote, Review


class DeckCardSaver:
    def __init__(self, deck):
        self.deck = deck

    @transaction.atomic
    def save(self, rows: list[dict]) -> None:
        existing = {c.id: c for c in self.deck.cards.all()}
        keep_ids = {self._save_row(existing, position, dict(row)).id for position, row in enumerate(rows)}
        self._remove(self.deck.cards.exclude(id__in=keep_ids))
        self.deck.save(update_fields=["updated_at"])

    def _save_row(self, existing: dict, position: int, row: dict) -> Card:
        card = existing.get(row.pop("id", None))
        row["position"] = position
        if card is None:
            return Card.objects.create(deck=self.deck, **row)
        for field, value in row.items():
            setattr(card, field, value)
        card.is_active = True
        card.save()
        return card

    @staticmethod
    def _remove(cards) -> None:
        studied = Exists(Review.objects.filter(card=OuterRef("pk")))
        noted = Exists(CardNote.objects.filter(card=OuterRef("pk")))
        touched_ids = set(cards.filter(studied | noted).values_list("id", flat=True))
        cards.filter(id__in=touched_ids).update(is_active=False)
        cards.exclude(id__in=touched_ids).delete()
