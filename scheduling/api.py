"""JSON for the calendars: free start times (pickers) and the tutor's events."""

import uuid

from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from rest_framework import status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import NotAuthenticated, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from accounts.permissions import IsTutor

from .availability import SlotFinder
from .booking import BookingError, BookingService
from .calendar_events import TutorCalendarEvents
from .emails import LessonMailer
from .followups import past_trial
from .models import BookingSettings, Lesson
from .series import SeriesExtender

PAST_MOVE = "Lessons can't be moved into the past, and a lesson that's over stays where it was."


def _parse(value: str | None, name: str):
    parsed = parse_datetime(value or "")
    if parsed is None or parsed.tzinfo is None:
        raise ValidationError({name: "Expected an ISO 8601 date-time with a time zone."})
    return parsed


def _lesson_being_changed(request):
    """When changing a booking, its current time should count as free. Malformed values are ignored."""
    token, pk = _as_uuid(request.GET.get("token")), request.GET.get("lesson", "")
    if token:
        return Lesson.objects.filter(manage_token=token).first()
    if pk.isdigit() and request.user.is_authenticated:
        return Lesson.objects.filter(pk=int(pk), student=request.user).first()
    return None


def _as_uuid(value: str | None) -> uuid.UUID | None:
    try:
        return uuid.UUID(value) if value else None
    except ValueError:
        return None


def _may_see_lesson_times(request) -> bool:
    return request.user.is_authenticated or past_trial(request.GET.get("trial", "")) is not None


@api_view(["GET"])
@permission_classes([AllowAny])
def slots(request):
    """Free start times. kind=trial is public (prospects); kind=lesson needs a login, or the
    private link of a trial someone already had (to pick their first lesson)."""
    kind = Lesson.Kind.LESSON if request.GET.get("kind") == "lesson" else Lesson.Kind.TRIAL
    if kind == Lesson.Kind.LESSON and not _may_see_lesson_times(request):
        raise NotAuthenticated
    minutes = BookingSettings.load().minutes_for(kind)
    starts = _free_starts(minutes, kind, _lesson_being_changed(request))
    return Response({"minutes": minutes, "slots": [s.isoformat() for s in starts]})


def _free_starts(minutes: int, kind: str, changing: Lesson | None) -> list:
    """A booking being changed counts as free, so nearby times fit; its own time isn't offered."""
    starts = SlotFinder().slots(minutes, exclude=changing, kind=kind)
    return [start for start in starts if changing is None or start != changing.start]


@api_view(["GET"])
@permission_classes([IsTutor])
def tutor_events(request):
    start, end = _parse(request.GET.get("start"), "start"), _parse(request.GET.get("end"), "end")
    SeriesExtender(BookingSettings.load()).extend_all()
    return Response(TutorCalendarEvents(start, end).all())


@api_view(["POST"])
@permission_classes([IsTutor])
def tutor_move(request, pk):
    """Dragging a lesson in the tutor's calendar."""
    lesson = get_object_or_404(Lesson.objects.scheduled(), pk=pk)
    start = _parse(request.data.get("start"), "start")
    if start <= timezone.now() or lesson.end <= timezone.now():
        return Response({"detail": PAST_MOVE}, status=status.HTTP_409_CONFLICT)
    try:
        BookingService().tutor_move(lesson, start)
    except BookingError as e:
        return Response({"detail": str(e)}, status=status.HTTP_409_CONFLICT)
    LessonMailer(lesson).send("changed", notify_tutor=False)
    return Response({"ok": True})
