"""The student side: a simple list of their lessons, and a calendar picker for booking or changing one."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from accounts.impersonation import Impersonation
from accounts.permissions import not_for_learners

from .booking import BookingError, BookingService
from .emails import LessonMailer
from .forms import PickTimeForm
from .models import BookingSettings, Lesson
from .picker import finish, run_booking, slots_url
from .zones import remember_zone


def student_page(view):
    """Tutored students only; the tutor is sent to their full calendar, learners to the free trial."""
    @login_required
    @not_for_learners
    def wrapper(request, *args, **kwargs):
        if request.user.is_tutor:
            return redirect("tutor_calendar")
        return view(request, *args, **kwargs)
    return wrapper


def _remember_zone(request, form):
    """Save the student's browser time zone, but not the tutor's while they 'view as student'."""
    if not Impersonation.is_active(request):
        remember_zone(request.user, form.cleaned_data["time_zone"])


def _own_lesson(request, pk):
    return get_object_or_404(Lesson.objects.scheduled(), pk=pk, student=request.user)


@student_page
def my_lessons(request):
    service, config = BookingService(), BookingSettings.load()
    upcoming = list(Lesson.objects.upcoming(timezone.now()).for_user(request.user))
    for lesson in upcoming:
        lesson.changeable = service.can_change(lesson, config)
    past = Lesson.objects.scheduled().for_user(request.user).filter(end__lte=timezone.now()).order_by("-start")[:5]
    return render(request, "scheduling/my_lessons.html", {"upcoming": upcoming, "past": past, "config": config})


def _picker_page(request, form, lesson=None):
    """Free times for a new lesson, or for moving one: a free trial they booked before becoming
    a student keeps its own length and trial times."""
    config, kind = BookingSettings.load(), lesson.kind if lesson else Lesson.Kind.LESSON
    return render(request, "scheduling/book.html", {
        "form": form, "lesson": lesson, "minutes": config.minutes_for(kind), "config": config,
        "slots_url": slots_url(kind, lesson),
    })


@student_page
def book_lesson(request):
    form = PickTimeForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        start = form.cleaned_data["start"]
        lesson = run_booking(form, lambda: BookingService().book_for_student(request.user, start))
        if lesson:
            _remember_zone(request, form)
            return finish(request, lesson, "booked", "Your lesson is booked.", "my_lessons")
    return _picker_page(request, form)


@student_page
def change_lesson(request, pk):
    lesson = _own_lesson(request, pk)
    form = PickTimeForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        start = form.cleaned_data["start"]
        if run_booking(form, lambda: BookingService().reschedule(lesson, start)):
            _remember_zone(request, form)
            return finish(request, lesson, "changed", "Your lesson has moved.", "my_lessons")
    return _picker_page(request, form, lesson)


@student_page
def cancel_lesson(request, pk):
    """Asks "Cancel this lesson?" with its time first; cancelling happens on the button press (POST)."""
    lesson = _own_lesson(request, pk)
    if request.method == "POST":
        return _cancel(request, lesson)
    if not BookingService().can_change(lesson):
        return redirect("my_lessons")  # too close: the list says to message the tutor
    return render(request, "scheduling/lesson_cancel.html", {"lesson": lesson})


def _cancel(request, lesson):
    try:
        BookingService().cancel(lesson)
    except BookingError as e:
        messages.error(request, str(e))
    else:
        LessonMailer(lesson).send("cancelled")
        messages.success(request, "Your lesson is cancelled.")
    return redirect("my_lessons")
