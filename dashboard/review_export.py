"""The reviews CSV: every flashcard answer, for spreadsheets now and ML training data later.

Card text comes from anyone with a free account, so text cells that a spreadsheet would
run as a formula (starting with = + - @, or a tab or carriage return) get a leading apostrophe.
"""

import csv

from django.utils import timezone

HEADER = ["reviewed_at", "student", "deck", "card_id", "front", "reading", "back", "rating", "correct",
          "response_ms", "was_new", "is_practice", "interval_before", "interval_after", "stability_before",
          "stability_after", "difficulty_before", "difficulty_after", "predicted_recall", "ease_before", "ease_after",
          "session_id", "reading_shown"]
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r")


def spreadsheet_safe(text: str) -> str:
    """Text a spreadsheet shows as text, never runs as a formula."""
    text = text or ""
    return "'" + text if text.startswith(FORMULA_STARTS) else text


def review_row(r) -> list:
    texts = [spreadsheet_safe(t) for t in (r.student.username, r.deck.title)]
    card = [spreadsheet_safe(t) for t in (r.card.front, r.card.reading, r.card.back)]
    return [timezone.localtime(r.reviewed_at).isoformat(), *texts, r.card_id, *card, r.get_rating_display(),
            int(r.correct), r.response_ms, int(r.was_new), int(r.is_practice), r.interval_before, r.interval_after,
            r.stability_before, r.stability_after, r.difficulty_before, r.difficulty_after, r.retrievability,
            r.ease_before, r.ease_after, r.session_id, int(r.reading_shown)]


def write_reviews(out, reviews) -> None:
    writer = csv.writer(out)
    writer.writerow(HEADER)
    for review in reviews.iterator():
        writer.writerow(review_row(review))
