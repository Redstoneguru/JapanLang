"""Confirming an email address: the link's page, and asking for the link again."""

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from .confirm_banner import ConfirmBanner
from .email_confirmation import resend_confirmation, user_for_code
from .models import User
from .permissions import tutor_required
from .verification import confirmed, confirmed_message


def confirm_email(request, code):
    """The emailed link. As with the other emailed links, a script presses the button as the
    page opens, so link checkers that open every link in an email can't confirm anything."""
    user = user_for_code(code)
    if user is None:
        return render(request, "accounts/confirm_email.html", {"user_to_confirm": None}, status=404)
    if request.method == "POST" or user.email_confirmed:
        return _confirmed(request, user)
    return render(request, "accounts/confirm_email.html", {"user_to_confirm": user})


def _confirmed(request, user: User):
    messages.success(request, confirmed_message(confirmed(user)))
    return redirect("home" if request.user == user else "login")


@require_POST
@login_required
def resend_my_confirmation(request):
    """The "resend it" button in the banner of someone who hasn't confirmed yet."""
    result = resend_confirmation(request.user)
    (messages.success if result.ok else messages.error)(request, result.message())
    return redirect(_back(request, "home"))


@require_POST
@login_required
def close_confirm_banner(request):
    """The banner's Close button: hides it for a week (accounts/confirm_banner.py)."""
    ConfirmBanner(request).close()
    return redirect(_back(request, "home"))


@require_POST
@login_required
@tutor_required
def resend_confirmation_for(request, pk):
    """The tutor resends the link, from a student's or a prospect's page."""
    person = get_object_or_404(User, pk=pk, role__in=[User.Role.STUDENT, User.Role.LEARNER])
    result = resend_confirmation(person)
    (messages.success if result.ok else messages.error)(request, result.message(for_tutor=True))
    return redirect(_back(request, "student_detail", pk=pk))


def _back(request, fallback: str, **kwargs):
    """The page the button was on (a `next` field), if it's on this site."""
    target = request.POST.get("next", "")
    ok = url_has_allowed_host_and_scheme(target, {request.get_host()}, require_https=request.is_secure())
    return target if target and ok else redirect(fallback, **kwargs).url
