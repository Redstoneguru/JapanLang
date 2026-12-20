"""What the home page's Review tile says when nothing is due.

It shows when learned cards come back, so a new learner who just saved their free cards
sees them counted ("5 cards saved, back for review tomorrow") instead of "all caught up".
"""

from django.db.models import Min
from django.utils import timezone

from . import srs
from .models import Card, CardState, Deck, Review

LEARNING = CardState.FSRSState.LEARNING
NOTHING_YET = "nothing to review yet"


class NextReviews:
    def __init__(self, student, now=None):
        self.student, self.now = student, now or timezone.now()
        self.today = srs.study_day_start(self.now, student.study_zone)

    def hint(self) -> str:
        first = self._learned().filter(due_at__gt=self.now).aggregate(first=Min("due_at"))["first"]
        if first is None:
            return NOTHING_YET
        day = srs.study_day_start(first, self.student.study_zone)
        count = self._learned().filter(due_at__lt=srs.next_study_day(day, self.student.study_zone)).count()
        return f"{count} card{'' if count == 1 else 's'} {self._verb()}back for review {self._when(day)}"

    def _learned(self):
        return learned_states(self.student)

    def _verb(self) -> str:
        """On their first day the cards were just saved (often from the free cards), so say so."""
        earlier = Review.objects.filter(student=self.student, reviewed_at__lt=self.today).exists()
        return "" if earlier else "saved, "

    def _when(self, day) -> str:
        days = round((day - self.today).total_seconds() / 86400)
        return {0: "later today", 1: "tomorrow"}.get(days, f"in {days} days")


def learned_states(student):
    """Learned cards in the decks they study (as the Review button counts them)."""
    decks = Deck.objects.filter(enrollments__student=student, enrollments__active=True)
    cards = Card.objects.filter(is_active=True, deck__in=decks)
    return CardState.objects.filter(student=student, card__in=cards).exclude(fsrs_state=LEARNING)
