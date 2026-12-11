from urllib.parse import urlencode

from django.contrib import messages
from django.shortcuts import redirect
from django.urls import reverse

from .booking import BookingError
from .emails import LessonMailer


def slots_url(kind: str, lesson=None, by_token: bool = False) -> str:
    """Where the calendar picker loads free times from. When changing a booking,
    its current time is passed along so it counts as free."""
    params = {"kind": kind}
    if lesson is not None:
        params["token" if by_token else "lesson"] = str(lesson.manage_token if by_token else lesson.pk)
    return f"{reverse('api_slots')}?{urlencode(params)}"


def run_booking(form, action):
    """Run a booking action. If it breaks a rule, show why on the form and return None."""
    try:
        return action()
    except BookingError as e:
        form.add_error(None, str(e))
        return None


def finish(request, lesson, event: str, message: str, to: str, **kwargs):
    """After a successful booking change: email everyone, confirm on screen, move on."""
    LessonMailer(lesson).send(event)
    messages.success(request, message)
    return redirect(to, **kwargs)
