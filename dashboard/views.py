import csv

from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from accounts.models import User
from accounts.permissions import tutor_required
from documents.models import Document
from flashcards.models import Deck, Review
from flashcards.services import deck_progress, enrolled_decks, study_summary
from leads.nudges import Nudges
from leads.views import landing
from scheduling.summary import next_lesson, todays_lessons

from .stats import student_stats, students_overview


def home(request):
    """Visitors who aren't logged in (e.g. from a social bio link) get the public home page."""
    if not request.user.is_authenticated:
        return landing(request)
    return tutor_home(request) if request.user.is_tutor else student_home(request)


def _active(role):
    return User.objects.filter(role=role, is_active=True).order_by("display_name", "username")


def tutor_home(request):
    recent_docs = Document.objects.filter(archived=False).select_related("student").order_by("-updated_at")[:6]
    return render(request, "dashboard/tutor_home.html", {
        "rows": students_overview(_active(User.Role.STUDENT)), "recent_docs": recent_docs,
        "today_lessons": todays_lessons(), "learner_rows": students_overview(_active(User.Role.LEARNER)),
    })


def student_home(request):
    user = request.user
    decks = [{"deck": d, "enrolled": True, **deck_progress(d, user)} for d in enrolled_decks(user).order_by("enrollments__added_at")]
    docs = Document.objects.visible_to(user).filter(archived=False)[:5]
    stats = student_stats(user, days=30)["summary"]
    return render(request, "dashboard/student_home.html", {
        "decks": decks, "docs": docs, "stats": stats, "summary": study_summary(user), "next_lesson": next_lesson(user),
        "nudge": Nudges.for_request(request).on_home() if user.is_learner else None,
    })


@login_required
def my_progress(request):
    return render(request, "dashboard/progress.html", {
        "student": request.user, "api_url": "/api/me/stats/", "nudge": _progress_nudge(request),
    })


def _progress_nudge(request):
    if not request.user.is_learner:
        return None
    recall = student_stats(request.user, days=7)["summary"]["estimated_recall"]
    return Nudges.for_request(request).on_progress(recall)


def _days(request):
    try:
        return max(7, min(365, int(request.GET.get("days", 30))))
    except ValueError:
        return 30


@api_view(["GET"])
def stats_api(request, pk=None):
    if pk is None:
        student = request.user
    else:
        if not request.user.is_tutor:
            raise PermissionDenied
        student = get_object_or_404(User, pk=pk)
    return Response(student_stats(student, days=_days(request)))


@login_required
@tutor_required
def export_reviews_csv(request, pk=None):
    """Every review as CSV: for spreadsheets now, ML training data later."""
    qs = Review.objects.select_related("student", "card", "deck").order_by("reviewed_at")
    name = "all-students"
    if pk is not None:
        student = get_object_or_404(User, pk=pk)
        qs = qs.filter(student=student)
        name = student.username
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="reviews-{name}-{timezone.localdate()}.csv"'
    writer = csv.writer(response)
    writer.writerow(
        ["reviewed_at", "student", "deck", "card_id", "front", "reading", "back", "rating", "correct",
         "response_ms", "was_new", "is_practice", "interval_before", "interval_after", "stability_before", "stability_after",
         "difficulty_before", "difficulty_after", "predicted_recall", "ease_before", "ease_after", "session_id", "reading_shown"]
    )
    for r in qs.iterator():
        writer.writerow(
            [timezone.localtime(r.reviewed_at).isoformat(), r.student.username, r.deck.title, r.card_id,
             r.card.front, r.card.reading, r.card.back, r.get_rating_display(), int(r.correct), r.response_ms,
             int(r.was_new), int(r.is_practice), r.interval_before, r.interval_after, r.stability_before, r.stability_after,
             r.difficulty_before, r.difficulty_after, r.retrievability, r.ease_before, r.ease_after, r.session_id, int(r.reading_shown)]
        )
    return response
