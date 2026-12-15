"""After a free trial, the prospect picks their first regular lesson from the private link
in their follow-up emails (the trial's own manage token): no account needed.

They can hold one upcoming lesson at a time. Once it's booked the page shows it and the
same calendar moves it. Payment is arranged by email for now (see planning.md).
"""

from django.http import Http404
from django.shortcuts import render
from django.utils import timezone

from accounts.signup_links import invite_after_first_lesson

from .booking import BookingService
from .emails import tutor_name
from .followups import past_trial
from .forms import PickTimeForm
from .models import BookingSettings, Lesson
from .picker import finish, run_booking, slots_url
from .zones import remember_zone


def had_trial(token) -> Lesson:
    trial = past_trial(token)
    if trial is None:
        raise Http404
    return trial


def booked_lesson(trial: Lesson) -> Lesson | None:
    return Lesson.objects.upcoming(timezone.now()).filter(prospect=trial.prospect, kind=Lesson.Kind.LESSON).first()


def _book_or_move(trial, booked, start):
    service = BookingService()
    return service.reschedule(booked, start) if booked else service.book_first_lesson(trial, start)


def first_lesson(request, token):
    trial = had_trial(token)
    booked = booked_lesson(trial)
    form = PickTimeForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        lesson = run_booking(form, lambda: _book_or_move(trial, booked, form.cleaned_data["start"]))
        if lesson:
            remember_zone(trial.prospect, form.cleaned_data["time_zone"])
            event, text = ("changed", "Your lesson has moved.") if booked else ("booked", _booked_text(trial))
            return finish(request, lesson, event, text, "first_lesson", token=token)
    return _page(request, form, trial, booked)


def _booked_text(trial: Lesson) -> str:
    """A first lesson also brings the invitation to make their account (once, if they have none)."""
    if invite_after_first_lesson(trial.prospect):
        return "Your first lesson is booked! We've also emailed you a link to create your account."
    return "Your first lesson is booked!"


def _page(request, form, trial, booked):
    config = BookingSettings.load()
    return render(request, "scheduling/first_lesson.html", {
        "form": form, "trial": trial, "booked": booked, "minutes": config.lesson_minutes, "config": config,
        "slots_url": slots_url(Lesson.Kind.LESSON, booked, by_token=True) + f"&trial={trial.manage_token}",
        "tutor_name": tutor_name(),
        "changeable": booked is not None and BookingService().can_change(booked, config),
    })
