"""Public pages for prospects: book a free trial, confirm it from the emailed link, then
see, change or cancel it from the link in their confirmation email."""

from django.contrib import messages
from django.core.cache import cache
from django.shortcuts import get_object_or_404, redirect, render

from .booking import BookingError, BookingService
from .emails import LessonMailer
from .forms import PickTimeForm, TrialBookingForm
from .models import BookingSettings, Lesson
from .picker import finish, run_booking, slots_url
from .trials import HOLD, lesson_for_code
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
            LessonMailer(lesson).send("confirm", notify_tutor=False)
            return redirect("trial_manage", token=lesson.manage_token)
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
    return run_booking(form, lambda: BookingService().book_trial(data["start"], form.prospect_details()))


def trial_confirm(request, code):
    """The link in the confirmation email. Confirming takes a click, so link checkers that
    open every link in an email can't confirm a booking by themselves."""
    lesson = lesson_for_code(code)
    if lesson is None:
        return render(request, "scheduling/trial_confirm.html", {"lesson": None}, status=404)
    if request.method == "POST":
        return _confirm(request, lesson)
    return render(request, "scheduling/trial_confirm.html", {"lesson": lesson})


def _confirm(request, lesson):
    was_pending = lesson.is_pending
    try:
        BookingService().confirm_trial(lesson)
    except BookingError as e:
        messages.error(request, str(e))
        return redirect("trial_book")
    if was_pending:
        return finish(request, lesson, "booked", "You're booked! We've emailed you the meeting link.",
                      "trial_manage", token=lesson.manage_token)
    return redirect("trial_manage", token=lesson.manage_token)


def trial_manage(request, token):
    lesson = _trial(token)
    return render(request, "scheduling/trial_manage.html", {
        "lesson": lesson, "changeable": BookingService().can_change(lesson), "config": BookingSettings.load(),
        "hold_minutes": int(HOLD.total_seconds() // 60),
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


def trial_cancel(request, token):
    """Asks "Cancel your trial?" first; cancelling happens on the button press (POST)."""
    lesson = _trial(token)
    if request.method == "POST":
        return _cancel(request, lesson)
    return render(request, "scheduling/trial_cancel.html", {"lesson": lesson})


def _cancel(request, lesson):
    was_pending = lesson.is_pending
    try:
        BookingService().cancel(lesson)
    except BookingError as e:
        messages.error(request, str(e))
        return redirect("trial_manage", token=lesson.manage_token)
    if was_pending:  # never confirmed, so it's gone and nobody needs an email
        messages.success(request, "Your booking is cancelled.")
        return redirect("trial_book")
    return finish(request, lesson, "cancelled", "Your trial is cancelled.", "trial_manage", token=lesson.manage_token)
