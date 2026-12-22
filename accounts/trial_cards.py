"""The free trial on /start/study/: a visitor's first few cards, studied before they
have an account. The page gets a deck's first MAX_SETS sets of TRIAL_SIZE cards; the tab
studies one set, and "Keep going" after a set opens the next (static/js/trial_source.js
counts them, per tab). The browser keeps their answers and sends
them with the sign-up form; here they're checked and recorded as the new account's
first reviews, as if they'd studied logged in (learned cards are due tomorrow).
"""

import json
from datetime import timedelta

from django.utils import timezone

from flashcards.models import Card, Review, StudySession
from flashcards.services import record_review
from flashcards.srs import LEARNING_STEPS

TRIAL_SIZE = 5
MAX_SETS = 4  # 20 free cards before an account is the most on offer
MAX_ANSWERS = 12 * TRIAL_SIZE * MAX_SETS  # a card rarely needs more than ~3 answers
MAX_RESPONSE_MS = 10 * 60 * 1000
# A new card is learned after one "Got it" per learning step, as when logged in.
# static/js/trial_rule.js hard-codes the same number (accounts/tests/test_rule_in_step.py checks).
GOT_IT_IN_A_ROW = len(LEARNING_STEPS)
RATINGS = {Review.Rating.AGAIN, Review.Rating.GOOD}  # the study page's Forgot / Got it
SESSION_KEY = "trial_cards"


def trial_card_json(card: Card) -> dict:
    """What the study page needs for one card (as the study API sends it)."""
    return {"id": card.pk, "front": card.front, "reading": card.reading, "back": card.back,
            "notes": card.notes, "deck_title": card.deck.title, "is_new": True}


def learned_count(answers: list[dict]) -> int:
    streaks = {}
    for a in answers:
        streaks[a["card"]] = streaks.get(a["card"], 0) + 1 if a["rating"] == Review.Rating.GOOD else 0
    return sum(1 for n in streaks.values() if n >= GOT_IT_IN_A_ROW)


class TrialCards:
    def __init__(self, request):
        self.session = request.session
        self.allowed = set(self.session.get(SESSION_KEY, []))  # kept even if the session is cleared later
        self.deck_has_more = False  # set by pick(): the deck has more than one set
        self.answered = 0  # set by save_to(): how many cards the saved answers cover

    def pick(self, decks) -> list[Card]:
        """The first sets of cards of the first picked deck that has any, remembered for
        checking answers. The tab decides how many of them to study."""
        size = TRIAL_SIZE * MAX_SETS
        for deck in decks:
            cards = list(deck.cards.filter(is_active=True).select_related("deck").order_by("position", "id")[:size])
            if cards:
                self.deck_has_more = len(cards) > TRIAL_SIZE
                self._hand_out(cards)
                return cards
        return []

    def _hand_out(self, cards) -> None:
        """Adds to the cards they may send answers for: the browser keeps a trial's cards once
        one is answered, even if they pick other decks after (static/js/trial_source.js).
        Only the first few sets of each library deck, so the list stays short."""
        handed_out = list(dict.fromkeys(self.session.get(SESSION_KEY, []) + [c.pk for c in cards]))
        self.session[SESSION_KEY] = handed_out
        self.allowed = set(handed_out)

    def parse(self, raw: str) -> list[dict]:
        """The submitted answers that make sense for this visitor's trial cards; anything else is dropped."""
        try:
            items = json.loads(raw or "[]")
        except ValueError:
            return []
        items = items[:MAX_ANSWERS] if isinstance(items, list) else []
        return [a for a in map(_clean, items) if a and a["card"] in self.allowed]

    def save_to(self, user, raw: str) -> int:
        """Records the answers on the new account. Returns how many cards they learned."""
        answers = _still_existing(self.parse(raw))
        self.session.pop(SESSION_KEY, None)
        self.answered = len({a["card"] for a in answers})
        if answers:
            _record(user, answers)
        return learned_count(answers)


def _clean(item) -> dict | None:
    if not isinstance(item, dict) or not isinstance(item.get("card"), int) or item.get("rating") not in RATINGS:
        return None
    ms = item.get("response_ms")
    ms = ms if isinstance(ms, int) and 0 <= ms <= MAX_RESPONSE_MS else None
    return {"card": item["card"], "rating": item["rating"], "response_ms": ms,
            "reading_shown": item.get("reading_shown") is True}


def _still_existing(answers: list[dict]) -> list[dict]:
    """Drops answers for cards deleted since the visitor was shown them (the tab keeps its
    cards for a while), so signing up never fails over a missing card."""
    existing = set(Card.objects.filter(pk__in={a["card"] for a in answers}).values_list("pk", flat=True))
    return [a for a in answers if a["card"] in existing]


def _record(user, answers: list[dict]) -> None:
    """One New session holding the trial's reviews, timed from how long they took to answer.
    Marked as the free trial, so these cards don't use up sign-up day's new-card limit."""
    cards = Card.objects.in_bulk({a["card"] for a in answers})
    took = timedelta(milliseconds=sum(a["response_ms"] or 0 for a in answers))
    session = StudySession.objects.create(
        student=user, mode=StudySession.Mode.NEW, started_at=timezone.now() - took, from_free_trial=True
    )
    for a in answers:
        record_review(user, cards[a["card"]], a["rating"], a["response_ms"], session, a["reading_shown"])
    session.ended_at = timezone.now()
    session.save(update_fields=["ended_at"])
