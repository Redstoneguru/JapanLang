"""Per-student study statistics for the tutor dashboard (and the student's own page).

Days (the daily chart, days studied, streaks) are the student's study days: 4am to
4am on their own clock, the same days the flashcard scheduler uses.
"""

import math
from datetime import timedelta

from django.db.models import Avg, Count, Max, Q
from django.utils import timezone

from flashcards.models import CardState, Review, StudySession
from flashcards.srs import retrievability_now, study_date

MAX_SESSION_MINUTES = 120  # cap sessions left open in a forgotten tab


def _session_minutes(student, since, zone):
    sessions = (
        StudySession.objects.filter(student=student, started_at__gte=since)
        .annotate(n=Count("reviews"), last=Max("reviews__reviewed_at"))
        .filter(n__gt=0)
    )
    per_day = {}
    total = 0.0
    for s in sessions:
        end = s.ended_at or s.last
        if s.last and end and s.last > end:
            end = s.last
        minutes = min(MAX_SESSION_MINUTES, max(0.5, (end - s.started_at).total_seconds() / 60))
        total += minutes
        day = study_date(s.started_at, zone)
        per_day[day] = per_day.get(day, 0) + minutes
    return total, per_day


def _streak(study_days, today):
    """Consecutive days studied, ending today (or yesterday if not yet today)."""
    day = today if today in study_days else today - timedelta(days=1)
    streak = 0
    while day in study_days:
        streak += 1
        day -= timedelta(days=1)
    return streak


def current_streak(student, now) -> int:
    """Days in a row they've studied, ending today (or yesterday), on their own study days."""
    zone = student.study_zone
    days = _study_days(Review.objects.filter(student=student), zone)
    return _streak(days, study_date(now, zone))


def _daily_counts(reviews, zone) -> dict:
    """Reviews and correct answers per study day."""
    by_day = {}
    for when, rating in reviews.values_list("reviewed_at", "rating"):
        row = by_day.setdefault(study_date(when, zone), {"n": 0, "correct": 0})
        row["n"] += 1
        row["correct"] += rating >= Review.Rating.HARD
    return by_day


def _study_days(reviews, zone) -> set:
    return {study_date(when, zone) for when in reviews.values_list("reviewed_at", flat=True)}


def _daily(days, today, by_day, minutes_by_day) -> list:
    """One row per day of the window, oldest first, including days with no study."""
    rows = []
    for d in (today - timedelta(days=i) for i in range(days - 1, -1, -1)):
        row = by_day.get(d, {})
        rows.append({"date": d.isoformat(), "reviews": row.get("n", 0), "correct": row.get("correct", 0),
                     "minutes": round(minutes_by_day.get(d, 0), 1)})
    return rows


def student_stats(student, days=30):
    now = timezone.now()
    zone = student.study_zone
    today = study_date(now, zone)
    since = now - timedelta(days=days)
    reviews = Review.objects.filter(student=student)
    window = reviews.filter(reviewed_at__gte=since)

    agg = window.aggregate(
        n=Count("id"),
        correct=Count("id", filter=Q(rating__gte=Review.Rating.HARD)),
        avg_ms=Avg("response_ms"),
    )
    week = reviews.filter(reviewed_at__gte=now - timedelta(days=7)).count()

    minutes_total, minutes_by_day = _session_minutes(student, since, zone)
    daily = _daily(days, today, _daily_counts(window, zone), minutes_by_day)

    # Hardest cards: highest share of "Again" answers (min. 3 reviews), all time.
    hardest = (
        reviews.values("card_id", "card__front", "card__reading", "card__back", "deck__title")
        .annotate(
            n=Count("id"),
            again=Count("id", filter=Q(rating=Review.Rating.AGAIN)),
            avg_ms=Avg("response_ms"),
            last=Max("reviewed_at"),
        )
        .filter(n__gte=3, again__gt=0)
    )
    hardest = sorted(hardest, key=lambda r: (r["again"] / r["n"], r["again"]), reverse=True)[:15]
    lapses = dict(
        CardState.objects.filter(student=student, card_id__in=[h["card_id"] for h in hardest]).values_list(
            "card_id", "lapses"
        )
    )
    hardest_cards = [
        {
            "card_id": h["card_id"],
            "front": h["card__front"],
            "reading": h["card__reading"],
            "back": h["card__back"],
            "deck": h["deck__title"],
            "reviews": h["n"],
            "again": h["again"],
            "again_rate": round(h["again"] / h["n"], 2),
            "lapses": lapses.get(h["card_id"], 0),
            "avg_seconds": round((h["avg_ms"] or 0) / 1000, 1),
        }
        for h in hardest
    ]

    decks = [
        {
            "deck_id": r["deck_id"],
            "deck": r["deck__title"],
            "reviews": r["n"],
            "accuracy": round(r["correct"] / r["n"], 2) if r["n"] else None,
            "last": timezone.localtime(r["last"]).isoformat() if r["last"] else None,
        }
        for r in reviews.values("deck_id", "deck__title")
        .annotate(
            n=Count("id"),
            correct=Count("id", filter=Q(rating__gte=Review.Rating.HARD)),
            last=Max("reviewed_at"),
        )
        .order_by("-last")
    ]

    states = CardState.objects.filter(student=student, card__is_active=True)
    learned = list(states.filter(fsrs_state=CardState.FSRSState.REVIEW))
    recall = [r for r in (retrievability_now(st, now) for st in learned) if r is not None]
    last_review = reviews.order_by("-reviewed_at").values_list("reviewed_at", flat=True).first()

    return {
        "student": {"id": student.id, "name": student.name, "username": student.username},
        "window_days": days,
        "summary": {
            "reviews_total": reviews.count(),
            "reviews_window": agg["n"],
            "reviews_7d": week,
            "accuracy_window": round(agg["correct"] / agg["n"], 2) if agg["n"] else None,
            "avg_answer_seconds": round((agg["avg_ms"] or 0) / 1000, 1) if agg["avg_ms"] else None,
            "study_minutes_window": math.ceil(minutes_total) if minutes_total else 0,
            "days_studied_window": sum(1 for d in daily if d["reviews"]),
            "streak": _streak(_study_days(reviews, zone), today),
            "cards_learned": len(learned),
            "estimated_recall": round(sum(recall) / len(recall), 2) if recall else None,
            "cards_due_now": states.filter(due_at__lte=now).exclude(fsrs_state=CardState.FSRSState.LEARNING).count(),
            "last_studied": timezone.localtime(last_review).isoformat() if last_review else None,
        },
        "daily": daily,
        "hardest_cards": hardest_cards,
        "decks": decks,
    }


def students_overview(students):
    """Small summary row per student for the tutor's home dashboard."""
    now = timezone.now()
    week_ago = now - timedelta(days=7)
    rows = []
    for s in students:
        r = Review.objects.filter(student=s)
        wk = r.filter(reviewed_at__gte=week_ago).aggregate(
            n=Count("id"), correct=Count("id", filter=Q(rating__gte=Review.Rating.HARD))
        )
        last = r.order_by("-reviewed_at").values_list("reviewed_at", flat=True).first()
        rows.append(
            {
                "student": s,
                "reviews_7d": wk["n"],
                "accuracy_7d": round(100 * wk["correct"] / wk["n"]) if wk["n"] else None,
                "last_studied": last,
                "due_now": CardState.objects.filter(student=s, due_at__lte=now, card__is_active=True)
                .exclude(fsrs_state=CardState.FSRSState.LEARNING).count(),
                "doc_count": s.documents.filter(archived=False).count(),
            }
        )
    return rows


def flashcard_summary(student) -> dict:
    """One line of flashcard progress for a page about someone (e.g. a prospect with an account):
    cards learned (FSRS review state, as on their own pages), reviews this week, last studied."""
    row = students_overview([student])[0]
    learned = CardState.objects.filter(student=student, fsrs_state=CardState.FSRSState.REVIEW).count()
    return {"learned": learned, "reviews_7d": row["reviews_7d"], "last_studied": row["last_studied"]}
