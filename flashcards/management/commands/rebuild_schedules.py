"""Recompute every card's FSRS schedule from the full review history.

    python manage.py rebuild_schedules

Run this after changing FSRS_DESIRED_RETENTION or FSRS_PARAMETERS so existing
cards follow the new settings. Reviews themselves are never changed, only the
derived FSRS numbers stored next to them.
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from flashcards.models import CardState, Review
from flashcards.replay import replay_all


class Command(BaseCommand):
    help = "Rebuild FSRS card states by replaying the review log."

    @transaction.atomic
    def handle(self, *args, **options):
        replay_all(Review, CardState, stdout=self.stdout)
        self.stdout.write(self.style.SUCCESS("Schedules rebuilt."))
