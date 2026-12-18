"""The tutor's side: full calendar, lesson details, open hours and booking settings."""

import hmac
import uuid

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_datetime
from django.views.decorators.http import require_POST

from accounts.permissions import tutor_required

from .booking import BookingError, BookingService
from .calendar_events import visible_hours
from .emails import LessonMailer
from .feed import site_url, tutor_feed
from .forms import BookingSettingsForm, LessonSeriesForm, TimeOffForm, TutorLessonForm, WeeklyAvailabilityForm
from .lesson_edits import LessonEditNotifier, LessonSnapshot
from .models import BookingSettings, Lesson, LessonSeries, TimeOff, WeeklyAvailability
from .series import SeriesExtender, stop_series
from .series_emails import SeriesMailer
from .time_off import cancel_clashes, clash_warning, short_day, with_clashes
from .zones import their_time


def lessons(count: int, kind: str = "") -> str:
    """"1 lesson", "3 future lessons"."""
    return f"{count} {kind}lesson{'s' if count != 1 else ''}"


def tutor_page(view):
    return login_required(tutor_required(view))


# ---------- calendar ----------
@tutor_page
def tutor_calendar(request):
    config = BookingSettings.load()
    first, last = visible_hours()
    return render(request, "scheduling/tutor_calendar.html", {
        "slot_min": first, "slot_max": last, "has_hours": WeeklyAvailability.objects.exists(),
        "feed_url": site_url(reverse("tutor_feed", args=[config.feed_token])),
    })


def feed(request, token):
    if not hmac.compare_digest(str(BookingSettings.load().feed_token), str(token)):
        raise Http404
    response = HttpResponse(tutor_feed(), content_type="text/calendar; charset=utf-8")
    response["Content-Disposition"] = 'inline; filename="japanlang-lessons.ics"'
    return response


@require_POST
@tutor_page
def feed_reset(request):
    """A new private address, if the old one may have leaked. The old one stops working."""
    BookingSettings.objects.filter(pk=BookingSettings.load().pk).update(feed_token=uuid.uuid4())
    messages.success(request, "Your calendar address has changed. Subscribe to the new one in your calendar app.")
    return redirect("tutor_calendar")


# ---------- lessons ----------
def _initial_start(request):
    start = parse_datetime(request.GET.get("start", ""))
    return timezone.localtime(start).replace(tzinfo=None) if start and start.tzinfo else None


@tutor_page
def lesson_new(request):
    config = BookingSettings.load()
    initial = {"start": _initial_start(request), "minutes": config.lesson_minutes,
               "meeting_link": config.default_meeting_link, "student": request.GET.get("student")}
    form = TutorLessonForm(request.POST or None, initial=initial, instance=Lesson(booked_by=request.user))
    if request.method == "POST" and form.is_valid():
        lesson = _save_lesson(request, form)
        if lesson:
            LessonMailer(lesson).send("booked", notify_tutor=False)
            return redirect("tutor_calendar")
    return render(request, "scheduling/lesson_form.html", {"form": form})


def _save_lesson(request, form):
    try:
        return BookingService().tutor_save(form.apply())
    except BookingError as e:
        form.add_error(None, str(e))
        return None


@tutor_page
def tutor_lesson(request, pk):
    lesson = get_object_or_404(Lesson.objects.select_related("student", "prospect", "series"), pk=pk)
    if request.method == "POST" and not lesson.is_scheduled:
        messages.error(request, "Only a booked lesson can be changed. Add a new lesson instead.")
        return redirect("tutor_lesson", pk=pk)
    before = LessonSnapshot.of(lesson)
    form = TutorLessonForm(request.POST or None, instance=lesson)
    if request.method == "POST" and form.is_valid() and _save_lesson(request, form):
        LessonEditNotifier(lesson, before).send()
        messages.success(request, "Lesson saved.")
        return redirect("tutor_lesson", pk=pk)
    return _lesson_page(request, lesson, form)


def _lesson_page(request, lesson, form):
    """The lesson's details, plus the time on the student's own clock if it differs from yours."""
    their_start = their_time(lesson.start, lesson.attendee_time_zone, BookingSettings.load().time_zone)
    return render(request, "scheduling/tutor_lesson.html", {"lesson": lesson, "form": form, "their_start": their_start})


@require_POST
@tutor_page
def tutor_cancel(request, pk):
    lesson = get_object_or_404(Lesson.objects.scheduled(), pk=pk)
    BookingService().cancel(lesson, by_tutor=True)
    LessonMailer(lesson).send("cancelled", notify_tutor=False)
    messages.success(request, f"Cancelled {lesson.attendee_name}'s lesson.")
    return redirect("tutor_calendar")


# ---------- open hours, time off, regular lessons, rules ----------
@tutor_page
def schedule_settings(request):
    config = BookingSettings.load()
    form = BookingSettingsForm(request.POST or None, instance=config)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Booking settings saved.")
        return redirect("schedule_settings")
    return render(request, "scheduling/settings.html", _settings_context(form))


def _settings_context(settings_form) -> dict:
    return {
        "settings_form": settings_form, "hours_form": WeeklyAvailabilityForm(), "off_form": TimeOffForm(),
        "series_form": LessonSeriesForm(), "hours": WeeklyAvailability.objects.all(),
        "time_off": with_clashes(TimeOff.objects.filter(end__gt=timezone.now())),
        "series": LessonSeries.objects.filter(active=True).select_related("student"),
        "tutor_zone": BookingSettings.load().time_zone,
    }


def _add(request, form_class, label):
    form = form_class(request.POST)
    if form.is_valid():
        messages.success(request, f"{label} added.")
        return form.save()
    errors = "; ".join(e for errs in form.errors.values() for e in errs)
    messages.error(request, f"{label} not added: {errors}")
    return None


@require_POST
@tutor_page
def hours_add(request):
    _add(request, WeeklyAvailabilityForm, "Open hours")
    return redirect("schedule_settings")


@require_POST
@tutor_page
def time_off_add(request):
    block = _add(request, TimeOffForm, "Time off")
    warning = clash_warning(block) if block else ""
    if warning:
        messages.warning(request, warning)
    return redirect("schedule_settings")


@require_POST
@tutor_page
def time_off_cancel_clashes(request, pk):
    cancelled = cancel_clashes(get_object_or_404(TimeOff, pk=pk))
    messages.success(request, f"Cancelled {lessons(cancelled)} and emailed everyone affected.")
    return redirect("schedule_settings")


@require_POST
@tutor_page
def series_add(request):
    series = _add(request, LessonSeriesForm, "Weekly lesson")
    if series:
        extender = SeriesExtender(BookingSettings.load())
        made, skipped = extender.extend(series), extender.skipped(series)
        upcoming = series.lessons.scheduled().order_by("start")[:4]
        emailed = SeriesMailer(series, upcoming, skipped).send("started")
        messages.info(request, series_added_message(made, skipped, emailed))
    return redirect("schedule_settings")


def series_added_message(made: int, skipped: list, emailed: bool) -> str:
    text = f"{made} lesson{'s' if made != 1 else ''} added to the calendar."
    if skipped:
        text += " Not added, because of another lesson or time off: " + ", ".join(map(short_day, skipped)) + "."
    return text + (" The student has been emailed the times." if emailed else "")


@require_POST
@tutor_page
def delete_item(request, kind, pk):
    model = {"hours": WeeklyAvailability, "time-off": TimeOff}.get(kind)
    if model is None:
        raise Http404
    get_object_or_404(model, pk=pk).delete()
    messages.success(request, "Removed.")
    return redirect("schedule_settings")


@require_POST
@tutor_page
def series_stop(request, pk):
    series = get_object_or_404(LessonSeries, pk=pk, active=True)
    cancelled = stop_series(series)
    emailed = SeriesMailer(series, cancelled).send("stopped")
    messages.success(request, f"Weekly lesson stopped. {lessons(len(cancelled), 'future ')} cancelled"
                              + (", and the student has been emailed the dates." if emailed else "."))
    return redirect("schedule_settings")
