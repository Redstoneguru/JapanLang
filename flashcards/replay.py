"""Rebuild every student's FSRS card states by replaying the review log.

Used by the migration that switched from SM-2 to FSRS, and by
`python manage.py rebuild_schedules` (e.g. after changing FSRS parameters or
desired retention). Works with real or migration-historical model classes.
"""

from collections import defaultdict

from scheduling.zones import zone

from . import srs


def _student_zones(Review) -> dict:
    """Each student's time zone, for the next-day rule (none before that field existed)."""
    User = Review._meta.get_field("student").related_model
    if not any(f.name == "time_zone" for f in User._meta.get_fields()):
        return {}
    return {pk: zone(name) for pk, name in User.objects.values_list("pk", "time_zone")}


def replay_all(Review, CardState, stdout=None):
    scheduler = srs.get_scheduler(fuzz=False)
    history = defaultdict(list)
    reviews = Review.objects.all()
    # Extra-practice answers never affect the schedule. (The check keeps this
    # usable from the older migration, before that field existed.)
    if any(f.name == "is_practice" for f in Review._meta.get_fields()):
        reviews = reviews.filter(is_practice=False)
    for r in reviews.order_by("reviewed_at", "id").iterator():
        history[(r.student_id, r.card_id)].append(r)

    zones = _student_zones(Review)
    states = {(s.student_id, s.card_id): s for s in CardState.objects.all()}
    updated_reviews = []
    for key, reviews in history.items():
        card = srs.FSRSCard()
        reps = lapses = 0
        for r in reviews:
            result = srs.review(card, r.rating, r.reviewed_at, r.response_ms, scheduler, zones.get(key[0]))
            was_review = card.state == srs.State.Review
            card = result.card
            r.stability_before, r.difficulty_before = result.stability_before, result.difficulty_before
            r.stability_after, r.difficulty_after = card.stability, card.difficulty
            r.retrievability = result.retrievability
            updated_reviews.append(r)
            if r.rating == 1:
                lapses += 1 if was_review else 0
                reps = 0
            else:
                reps += 1

        state = states.get(key) or CardState(student_id=key[0], card_id=key[1])
        last = reviews[-1]
        state.fsrs_state = card.state.value
        state.step = card.step
        state.stability = card.stability
        state.difficulty = card.difficulty
        state.due_at = card.due
        state.last_reviewed_at = card.last_review
        state.interval_days = round((card.due - last.reviewed_at).total_seconds() / 86400, 5)
        state.reps = reps
        state.lapses = lapses
        state.total_reviews = len(reviews)
        state.save()

    Review.objects.bulk_update(
        updated_reviews,
        ["stability_before", "stability_after", "difficulty_before", "difficulty_after",
         "retrievability"],
        batch_size=500,
    )
    if stdout:
        stdout.write(f"Replayed {len(updated_reviews)} reviews across {len(history)} student-card pairs.")
    return len(updated_reviews)
