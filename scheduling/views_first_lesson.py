"""After a free trial, the prospect picks their first regular lesson from the private link
in their follow-up emails (the trial's own manage token): no account needed.

They can hold one upcoming lesson at a time. Once it's booked the page shows it and the
same calendar moves it. Payment is arranged by email for now (see planning.md).
"""

import uuid

from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone

from accounts.signup_links import INVITED, JOINED, welcome_after_first_lesson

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


def became_student(token) -> bool:
    """Their trial's prospect is now a student: lessons live in their account instead."""
    try:
        token = uuid.UUID(str(token))
    except ValueError:
        return False
    return Lesson.objects.filter(manage_token=token, kind=Lesson.Kind.TRIAL, prospect__student__isnull=False).exists()


def first_lesson(request, token):
    if became_student(token):  # an old link from a follow-up email: log in to book (U4)
        return redirect("my_lessons")
    trial = had_trial(token)
    booked = booked_lesson(trial)
    form = PickTimeForm(request.POST or None)
    lesson = _pick(form, trial, booked) if request.method == "POST" and form.is_valid() else None
    if lesson:
        event, text = ("changed", "Your lesson has moved.") if booked else ("booked", _booked_text(trial))
        return finish(request, lesson, event, text, "first_lesson", token=token)
    return _page(request, form, trial, booked)


def _pick(form, trial: Lesson, booked: Lesson | None) -> Lesson | None:
    lesson = run_booking(form, lambda: _book_or_move(trial, booked, form.cleaned_data["start"]))
    if lesson:
        remember_zone(trial.prospect, form.cleaned_data["time_zone"])
    return lesson


BOOKED_TEXT = {
    INVITED: "Your first lesson is booked! We've also emailed you a link to create your account.",
    JOINED: "Your first lesson is booked! It's in your account now: log in to see it under Lessons.",
}


def _booked_text(trial: Lesson) -> str:
    """A first lesson also brings them into an account (accounts/signup_links.py)."""
    return BOOKED_TEXT.get(welcome_after_first_lesson(trial.prospect), "Your first lesson is booked!")


def _page(request, form, trial, booked):
    config = BookingSettings.load()
    return render(request, "scheduling/first_lesson.html", {
        "form": form, "trial": trial, "booked": booked, "minutes": config.lesson_minutes, "config": config,
        "slots_url": slots_url(Lesson.Kind.LESSON, booked, by_token=True) + f"&trial={trial.manage_token}",
        "tutor_name": tutor_name(), "had_lesson": had_lesson(trial),
        "changeable": booked is not None and BookingService().can_change(booked, config),
    })


def had_lesson(trial: Lesson) -> bool:
    """They've already had a regular lesson, so the next one isn't their first."""
    past = Lesson.objects.scheduled().filter(prospect=trial.prospect, kind=Lesson.Kind.LESSON, end__lte=timezone.now())
    return past.exists()
