"""Create (or refresh) the premade library decks.

    python manage.py seed_decks

Safe to run again: decks are matched by title, and cards by their front text,
so existing review history is kept.
"""

import json
from pathlib import Path

from django.core.management.base import BaseCommand
from django.db import transaction

from accounts.models import User
from flashcards.models import Card, Deck, DeckEnrollment

# Library decks every new student starts with.
DEFAULT_DECKS = {"Hiragana"}

SEED_DIR = Path(__file__).resolve().parents[2] / "seed"

GOJUON = [
    ("あ", "a"), ("い", "i"), ("う", "u"), ("え", "e"), ("お", "o"),
    ("か", "ka"), ("き", "ki"), ("く", "ku"), ("け", "ke"), ("こ", "ko"),
    ("さ", "sa"), ("し", "shi"), ("す", "su"), ("せ", "se"), ("そ", "so"),
    ("た", "ta"), ("ち", "chi"), ("つ", "tsu"), ("て", "te"), ("と", "to"),
    ("な", "na"), ("に", "ni"), ("ぬ", "nu"), ("ね", "ne"), ("の", "no"),
    ("は", "ha"), ("ひ", "hi"), ("ふ", "fu"), ("へ", "he"), ("ほ", "ho"),
    ("ま", "ma"), ("み", "mi"), ("む", "mu"), ("め", "me"), ("も", "mo"),
    ("や", "ya"), ("ゆ", "yu"), ("よ", "yo"),
    ("ら", "ra"), ("り", "ri"), ("る", "ru"), ("れ", "re"), ("ろ", "ro"),
    ("わ", "wa"), ("を", "wo (o)"), ("ん", "n"),
]
DAKUTEN = [
    ("が", "ga"), ("ぎ", "gi"), ("ぐ", "gu"), ("げ", "ge"), ("ご", "go"),
    ("ざ", "za"), ("じ", "ji"), ("ず", "zu"), ("ぜ", "ze"), ("ぞ", "zo"),
    ("だ", "da"), ("ぢ", "ji (di)"), ("づ", "zu (du)"), ("で", "de"), ("ど", "do"),
    ("ば", "ba"), ("び", "bi"), ("ぶ", "bu"), ("べ", "be"), ("ぼ", "bo"),
    ("ぱ", "pa"), ("ぴ", "pi"), ("ぷ", "pu"), ("ぺ", "pe"), ("ぽ", "po"),
]


def to_katakana(text):
    return "".join(chr(ord(ch) + 0x60) if "ぁ" <= ch <= "ゖ" else ch for ch in text)


def kana_decks():
    hira = [(k, "", r) for k, r in GOJUON + DAKUTEN]
    kata = [(to_katakana(k), "", r) for k, r in GOJUON + DAKUTEN]
    return [
        {
            "title": "Hiragana",
            "category": "Kana",
            "description": "All 46 basic hiragana plus dakuten (゛) and handakuten (゜) forms. Answer with the romaji.",
            "cards": hira,
        },
        {
            "title": "Katakana",
            "category": "Kana",
            "description": "All 46 basic katakana plus dakuten and handakuten forms. Answer with the romaji.",
            "cards": kata,
        },
    ]


class Command(BaseCommand):
    help = "Create or update the premade library decks."

    @transaction.atomic
    def handle(self, *args, **options):
        decks = kana_decks() + json.loads((SEED_DIR / "decks.json").read_text(encoding="utf-8"))
        for spec in decks:
            deck, created = Deck.objects.get_or_create(
                title=spec["title"], is_library=True,
                defaults={"category": spec["category"], "description": spec["description"]},
            )
            deck.category = spec["category"]
            deck.description = spec["description"]
            if created:
                deck.is_default = deck.title in DEFAULT_DECKS
            deck.save()
            existing = {c.front: c for c in deck.cards.all()}
            added = 0
            for position, (front, reading, back) in enumerate(spec["cards"]):
                card = existing.get(front)
                if card:
                    card.reading, card.back, card.position, card.is_active = reading, back, position, True
                    card.save()
                else:
                    Card.objects.create(deck=deck, front=front, reading=reading, back=back, position=position)
                    added += 1
            verb = "Created" if created else "Updated"
            self.stdout.write(f"{verb} '{deck.title}' ({len(spec['cards'])} cards, {added} new)")
        # Anyone created before the decks existed gets the default deck(s) now.
        for user in User.objects.filter(enrollments__isnull=True):
            DeckEnrollment.enroll_defaults(user)
        self.stdout.write(self.style.SUCCESS("Library decks are ready."))
