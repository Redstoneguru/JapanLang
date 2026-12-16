"""The "check your email" page's actions, for a free trial nobody has confirmed yet: send
the email again, fix a mistyped address, and let the page notice when it's confirmed."""

from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from .booking import BookingService
from .confirmation_email import ConfirmationEmail
from .forms import ChangeEmailForm
from .picker import run_booking
from .views_public import _trial, over_rate_limit, pending_page


def trial_status(request, token):
    """Polled by the waiting page, so it can show "You're booked!" once they confirm anywhere."""
    return JsonResponse({"status": _trial(token).status})


@require_POST
def trial_resend(request, token):
    lesson = _trial(token)
    if not lesson.is_pending:
        return redirect("trial_manage", token=token)
    return pending_page(request, lesson, ConfirmationEmail(lesson).send(), resent=True)


def trial_change_email(request, token):
    lesson = _trial(token)
    if not lesson.is_pending:
        return redirect("trial_manage", token=token)
    form = ChangeEmailForm(request.POST or None, initial={"email": lesson.prospect.email})
    if request.method == "POST" and form.is_valid():
        moved = _move(request, form, lesson)
        if moved:
            return pending_page(request, moved, ConfirmationEmail(moved).send())
    return render(request, "scheduling/trial_change_email.html", {"form": form, "lesson": lesson})


def _move(request, form, lesson):
    """Changing the address sends a new email, so it shares the booking limit per visitor."""
    if over_rate_limit(request):
        form.add_error(None, "Sorry, that's too many changes for now. Please try again later.")
        return None
    email = form.cleaned_data["email"]
    return run_booking(form, lambda: BookingService().change_trial_email(lesson, email))
