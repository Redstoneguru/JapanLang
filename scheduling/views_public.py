"""Public pages for prospects: book a free trial, confirm it from the emailed link, then
see, change or cancel it from the link in their confirmation email."""

from django.contrib import messages
from django.core.cache import cache
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone

from accounts.identity import link_to_owner
from accounts.impersonation import Impersonation
from accounts.proved_email import ProvedEmail
from accounts.verification import confirm_signed_in_owner
from config import bot_check
from config.client_ip import client_ip
from leads.learner_trial import LearnerTrial
from leads.tracking import booking_utm, count_visit

from .booking import BookingError, BookingService
from .confirmation_email import ConfirmationEmail
from .email_keys import reaches_same_inbox
from .emails import LessonMailer, tutor_name
from .feed import single_lesson
from .head_start import HeadStart
from .forms import PickTimeForm, TrialBookingForm
from .models import BookingSettings, Lesson
from .picker import finish, run_booking, slots_url
from .remembered_trial import remember_trial, remembered_trial
from .trial_timeline import TrialTimeline
from .trials import CONFIRM_LINK_WORKS_FOR, HOLD, REPLACED, STUDENT_EMAIL, dead_code_reason, lesson_for_code
from .webmail import inbox_for
from .zones import remember_zone

BOOKINGS_PER_HOUR = 5


def over_rate_limit(request) -> bool:
    key = f"trial-bookings:{client_ip(request)}"
    count = cache.get_or_set(key, 0, timeout=3600)
    if count >= BOOKINGS_PER_HOUR:
        return True
    cache.incr(key)
    return False


def _trial(token):
    return get_object_or_404(Lesson.objects.select_related("prospect"), manage_token=token, kind=Lesson.Kind.TRIAL)


def _find_trial(token) -> Lesson | None:
    return Lesson.objects.select_related("prospect").filter(manage_token=token, kind=Lesson.Kind.TRIAL).first()


def trial_book(request):
    """Tutored students book regular lessons instead; learners book a trial like anyone else,
    unless they already have one coming up (then they get its page)."""
    if request.user.is_authenticated and request.user.is_student and not request.user.is_learner:
        return redirect("book_lesson")
    if _learners_trial(request):
        return _to_their_trial(request)
    count_visit(request)
    form = TrialBookingForm(request.POST or None, initial=_initial(request), from_app=_is_learner(request))
    if request.method == "POST" and form.is_valid():
        lesson = _book_trial(request, form)
        if lesson:
            return _after_booking(request, lesson)
    return _trial_book_page(request, form)


ALREADY_BOOKED = "You already have a free trial booked. You can change or cancel it here."


def _learners_trial(request) -> Lesson | None:
    """A logged-in learner's own upcoming trial: they get its page, not a picker they can't use."""
    return LearnerTrial(request.user).upcoming if _is_learner(request) else None


def _to_their_trial(request):
    messages.info(request, ALREADY_BOOKED)
    return redirect("trial_manage", token=_learners_trial(request).manage_token)


def _after_booking(request, lesson):
    """Usually a confirmation email; a logged-in learner whose account already proved this
    address is booked straight away instead."""
    if _owns_confirmed_email(request, lesson.prospect.email):
        return _confirm(request, lesson)
    return pending_page(request, lesson, ConfirmationEmail(lesson).send())


RESEND_NOTICES = {
    ConfirmationEmail.SENT: (messages.SUCCESS, "We've sent it again to {email}. It can take a minute or two to arrive."),
    ConfirmationEmail.TOO_SOON: (messages.INFO, "We sent it to {email} less than a minute ago. "
                                                "Give it a moment to arrive, and check your spam folder."),
    ConfirmationEmail.TOO_MANY: (messages.WARNING, "We've already emailed {email} several times today, so we won't "
                                                   "send another. The link in any of those emails will confirm your "
                                                   "trial: check your inbox and spam folder."),
}


def pending_page(request, lesson, outcome: str, resent: bool = False):
    """The "confirm your email" page, saying what happened to the email. It owns up when none
    went out; "already emailed you" only makes sense after an earlier email to that address."""
    url = reverse("trial_manage", args=[lesson.manage_token])
    if outcome == ConfirmationEmail.BLOCKED or (outcome != ConfirmationEmail.SENT and not resent):
        return redirect(url + "?unsent=1")
    if resent:
        level, text = RESEND_NOTICES[outcome]
        messages.add_message(request, level, text.format(email=lesson.prospect.email))
    return redirect(url)


def _owns_confirmed_email(request, email: str) -> bool:
    user = request.user
    return user.is_authenticated and user.email_confirmed and reaches_same_inbox(user.email, email)


def _booking_account(request, email: str) -> dict:
    """A learner booking for their own address: the booking is theirs from the start (accounts/identity.py)."""
    own = _is_learner(request) and reaches_same_inbox(request.user.email, email)
    return {"account": request.user} if own else {}


def _is_learner(request) -> bool:
    return request.user.is_authenticated and request.user.is_learner


def _initial(request) -> dict:
    """Pages that link here can fill in where the visitor came from, e.g. ?from=<a free guide's title>.
    A logged-in learner's name and email come from their account."""
    initial = {"heard_from": request.GET.get("from", "")[:200]}
    if _is_learner(request):
        initial.update(name=request.user.name, email=request.user.email)
    return initial


def _trial_book_page(request, form):
    config = BookingSettings.load()
    return render(request, "scheduling/trial_book.html", {
        "form": form, "minutes": config.trial_minutes, "config": config, "slots_url": slots_url(Lesson.Kind.TRIAL),
        "my_trial": remembered_trial(request), "login_to_book": STUDENT_EMAIL in form.non_field_errors(),
    })


TRY_LATER = "Sorry, we couldn't take that booking. Please try again later."


def _why_refused(request, data) -> str:
    """Why this booking is turned away before it's checked, or "". A failed bot check says what
    to do (a real person can tick the box again); the spam trap and rate limit stay vague."""
    if data["website"]:
        return TRY_LATER
    if not bot_check.passes(request):
        return bot_check.FAILED
    return TRY_LATER if over_rate_limit(request) else ""


def _book_trial(request, form):
    data = form.cleaned_data
    reason = _why_refused(request, data)
    if reason:
        form.add_error(None, reason)
        return None
    details = form.prospect_details() | booking_utm(request) | _booking_account(request, data["email"])
    if Impersonation.is_active(request):  # the tutor's browser, not the learner's
        details["time_zone"] = ""
    return run_booking(form, lambda: BookingService().book_trial(data["start"], details))


def trial_confirm(request, code):
    """The link in the confirmation email. The page confirms by itself as it loads (a
    script presses the button), so people only have to click the link. Link checkers that
    open every link in an email don't run scripts, so they can't confirm a booking."""
    lesson = lesson_for_code(code)
    if lesson is None:
        return _link_gone(request, "scheduling/trial_confirm.html", dead_code_reason(code))
    if request.method == "POST":
        return _confirm(request, lesson)
    if lesson.is_scheduled:
        return redirect("trial_manage", token=lesson.manage_token)
    return render(request, "scheduling/trial_confirm.html", {"lesson": lesson})


def _confirm(request, lesson):
    was_pending = lesson.is_pending
    try:
        BookingService().confirm_trial(lesson)
    except BookingError as e:
        messages.error(request, str(e))
        return redirect("trial_book")
    if lesson.prospect:
        confirm_signed_in_owner(request, lesson.prospect.email)  # the link came to their inbox
        link_to_owner(lesson.prospect)  # a confirmed account with this address now has this trial
        ProvedEmail(request).remember(lesson.prospect.email)  # so signing up here needn't confirm again
    return _booked(lesson) if was_pending else redirect("trial_manage", token=lesson.manage_token)


def _booked(lesson):
    """Just confirmed: tell everyone, then show the "You're booked!" page."""
    LessonMailer(lesson).send("booked")
    return redirect(reverse("trial_manage", args=[lesson.manage_token]) + "?confirmed=1")


def _link_gone(request, template: str, reason: str):
    """A dead trial link, saying why as best we know (scheduling/trials.dead_code_reason)."""
    context = {"lesson": None, "reason": reason, "link_works_days": CONFIRM_LINK_WORKS_FOR.days}
    return render(request, template, context, status=404)


def trial_manage(request, token):
    lesson = _find_trial(token)
    if lesson is None:  # an old link: changing the booking's email gives it a new one
        return _link_gone(request, "scheduling/trial_link_gone.html", REPLACED)
    response = render(request, "scheduling/trial_manage.html", _manage_context(request, lesson))
    remember_trial(response, lesson)  # the public pages can now show "You're booked"
    return response


def _manage_context(request, lesson) -> dict:
    return {
        "lesson": lesson, "changeable": BookingService().can_change(lesson), "config": BookingSettings.load(),
        "hold_minutes": int(HOLD.total_seconds() // 60), "tutor_name": tutor_name(),
        "just_confirmed": lesson.is_scheduled and request.GET.get("confirmed") == "1",
        "head_start": HeadStart(request, lesson), "timeline": TrialTimeline(lesson),
        **(_pending_context(request, lesson) if lesson.is_pending else {}),
    }


def _pending_context(request, lesson) -> dict:
    return {
        "email_unsent": request.GET.get("unsent") == "1", "inbox": inbox_for(lesson.prospect.email),
        "hold_over": lesson.hold_until <= timezone.now(), "link_works_days": CONFIRM_LINK_WORKS_FOR.days,
    }


def trial_calendar_file(request, token):
    """The trial as a calendar file, for the "Add to my calendar" button."""
    lesson = _trial(token)
    if not lesson.is_scheduled:
        raise Http404
    response = HttpResponse(single_lesson(lesson), content_type="text/calendar")
    response["Content-Disposition"] = 'attachment; filename="japanese-trial-lesson.ics"'
    return response


def trial_change(request, token):
    lesson = _trial(token)
    form = PickTimeForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        start = form.cleaned_data["start"]
        if run_booking(form, lambda: BookingService().reschedule(lesson, start)):
            if not Impersonation.is_active(request):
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
    if not (lesson.is_pending or BookingService().can_change(lesson)):  # the button would only fail
        return redirect("trial_manage", token=lesson.manage_token)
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
