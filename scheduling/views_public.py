"""Public pages for prospects: book a free trial, then see, change or cancel it from the emailed link."""

from django.contrib import messages
from django.core.cache import cache
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .booking import BookingError, BookingService
from .emails import LessonMailer
from .forms import PickTimeForm, TrialBookingForm
from .models import BookingSettings, Lesson
from .picker import finish, run_booking, slots_url
from .zones import remember_zone

BOOKINGS_PER_HOUR = 5


def client_ip(request) -> str:
    """Apache adds the visitor's address as the last X-Forwarded-For entry."""
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return forwarded.split(",")[-1].strip() or request.META.get("REMOTE_ADDR", "")


def over_rate_limit(request) -> bool:
    key = f"trial-bookings:{client_ip(request)}"
    count = cache.get_or_set(key, 0, timeout=3600)
    if count >= BOOKINGS_PER_HOUR:
        return True
    cache.incr(key)
    return False


def _trial(token):
    return get_object_or_404(Lesson.objects.select_related("prospect"), manage_token=token, kind=Lesson.Kind.TRIAL)


def trial_book(request):
    if request.user.is_authenticated and request.user.is_student:
        return redirect("book_lesson")
    form = TrialBookingForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        lesson = _book_trial(request, form)
        if lesson:
            return finish(request, lesson, "booked", "You're booked! We've emailed you the details.",
                          "trial_manage", token=lesson.manage_token)
    return _trial_book_page(request, form)


def _trial_book_page(request, form):
    config = BookingSettings.load()
    return render(request, "scheduling/trial_book.html", {
        "form": form, "minutes": config.trial_minutes, "config": config, "slots_url": slots_url(Lesson.Kind.TRIAL),
    })


def _book_trial(request, form):
    data = form.cleaned_data
    if data["website"] or over_rate_limit(request):
        form.add_error(None, "Sorry, we couldn't take that booking. Please try again later.")
        return None
    book = lambda: BookingService().book_trial(
        data["name"], data["email"], data["message"], data["start"], data["time_zone"]
    )
    return run_booking(form, book)


def trial_manage(request, token):
    lesson = _trial(token)
    return render(request, "scheduling/trial_manage.html", {
        "lesson": lesson, "changeable": BookingService().can_change(lesson), "config": BookingSettings.load(),
    })


def trial_change(request, token):
    lesson = _trial(token)
    form = PickTimeForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        start = form.cleaned_data["start"]
        if run_booking(form, lambda: BookingService().reschedule(lesson, start)):
            remember_zone(lesson.prospect, form.cleaned_data["time_zone"])
            return finish(request, lesson, "changed", "Your trial has moved.", "trial_manage", token=token)
    return _trial_change_page(request, form, lesson)


def _trial_change_page(request, form, lesson):
    config = BookingSettings.load()
    return render(request, "scheduling/book.html", {
        "form": form, "lesson": lesson, "minutes": config.trial_minutes, "config": config, "trial": True,
        "slots_url": slots_url(Lesson.Kind.TRIAL, lesson, by_token=True),
    })


@require_POST
def trial_cancel(request, token):
    lesson = _trial(token)
    try:
        BookingService().cancel(lesson)
    except BookingError as e:
        messages.error(request, str(e))
    else:
        LessonMailer(lesson).send("cancelled")
        messages.success(request, "Your trial is cancelled.")
    return redirect("trial_manage", token=token)
