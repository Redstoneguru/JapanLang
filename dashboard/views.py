from django.contrib.auth.decorators import login_required
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.utils.http import content_disposition_header
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from accounts.learner_lists import recently_active_learners
from accounts.models import User
from accounts.permissions import tutor_required
from documents.models import Document
from flashcards.models import Deck, Review
from flashcards.home_hero import HomeHero
from flashcards.review_forecast import ReviewForecast
from flashcards.services import deck_progress, enrolled_decks, study_summary
from leads.learner_trial import LearnerTrial
from leads.nudges import Nudges
from leads.views import landing
from scheduling.summary import next_lesson, todays_lessons

from .activity_grid import ActivityGrid
from .review_export import write_reviews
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
        "today_lessons": todays_lessons(), "learner_rows": students_overview(recently_active_learners()),
    })


def student_home(request):
    user = request.user
    decks = [{"deck": d, "enrolled": True, **deck_progress(d, user)} for d in enrolled_decks(user).order_by("enrollments__added_at")]
    docs = Document.objects.visible_to(user).filter(archived=False)[:5]
    stats, summary = student_stats(user, days=30)["summary"], study_summary(user)
    forecast = ReviewForecast(user)
    return render(request, "dashboard/student_home.html", {
        "decks": decks, "docs": docs, "stats": stats, "summary": summary, "next_lesson": next_lesson(user),
        "hero": HomeHero(user, summary, forecast), "forecast": forecast,
        "nudge": Nudges.for_request(request).on_home() if user.is_learner else None,
        "my_trial_lesson": LearnerTrial(user).upcoming if user.is_learner else None,
    })


@login_required
def my_progress(request):
    return render(request, "dashboard/progress.html", {
        "student": request.user, "api_url": "/api/me/stats/", "nudge": _progress_nudge(request),
        "activity": ActivityGrid(request.user),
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
    """Every review as CSV (dashboard/review_export.py)."""
    qs = Review.objects.select_related("student", "card", "deck").order_by("reviewed_at")
    name = "all-students"
    if pk is not None:
        student = get_object_or_404(User, pk=pk)
        qs, name = qs.filter(student=student), student.username
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    # Usernames can be in any script (ゆき): this header form keeps them readable for browsers.
    response["Content-Disposition"] = content_disposition_header(True, f"reviews-{name}-{timezone.localdate()}.csv")
    write_reviews(response, qs)
    return response
