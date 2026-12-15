from functools import partial

from django import forms
from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import IntegrityError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import urlencode
from django.views.decorators.http import require_POST

from dashboard.stats import students_overview
from flashcards.models import Deck
from flashcards.services import enrolled_decks
from leads.limits import RateLimit
from leads.showcase import library_decks
from leads.models import FunnelCount
from scheduling.models import Prospect
from scheduling.summary import student_schedule

from .deck_choice import DeckChoice
from .deletion import delete_account as delete_learner, why_not_deletable
from .forms import EMAIL_TAKEN, AddStudentForm, DeckPickForm, DeleteAccountForm, LearnerSignupForm, SettingsForm, StudentNotesForm
from .impersonation import Impersonation
from .invites import send_invite
from .learners import learner_with_email, sign_up
from .models import User
from .permissions import tutor_required
from .student_accounts import add_student, take_on_learner
from .trial_cards import TrialCards, trial_card_json

SIGNUPS = RateLimit("learner-signups", per_hour=5)
# "There's already an account with this email" tells whoever sees it that the address is
# registered, so one connection only gets a few such answers an hour.
TAKEN_EMAIL_ANSWERS = RateLimit("signup-taken-email", per_hour=5)
TOO_MANY = "Sorry, too many sign-ups from your connection. Please try again later."
ONLY_THEY_CAN_DELETE = "You're viewing as this learner. Only they can delete their account."


@login_required
@tutor_required
def student_list(request):
    """Everyone who studies here, and the form to add a student (prefilled from a trial booking)."""
    prospect = _prospect_from(request)
    form = AddStudentForm(request.POST or None, initial=_prospect_initial(prospect))
    if request.method == "POST" and form.is_valid():
        added = add_student(form.cleaned_data["name"], form.cleaned_data["email"], prospect)
        messages.success(request, added.message)
        return redirect("student_detail", pk=added.student.pk)
    return render(request, "accounts/student_list.html", _student_list_context(form, prospect))


def _student_list_context(form, prospect) -> dict:
    students = User.objects.filter(role=User.Role.STUDENT).order_by("-is_active", "display_name", "username")
    learners = User.objects.filter(role=User.Role.LEARNER, is_active=True).order_by("-date_joined")
    return {
        "rows": students_overview(students), "learner_rows": students_overview(learners), "form": form,
        "prospect": prospect, "prospect_learner": learner_with_email(prospect.email) if prospect else None,
    }


def _prospect_from(request):
    """A prospect being turned into a student (from their trial lesson's page)."""
    pk = request.GET.get("prospect") or request.POST.get("prospect")
    return Prospect.objects.filter(pk=pk, student__isnull=True).first() if pk else None


def _prospect_initial(prospect):
    """Prefill the new-student form with the name and email they booked with."""
    return {"name": prospect.name, "email": prospect.email} if prospect else None


@login_required
@tutor_required
def student_detail(request, pk):
    student = get_object_or_404(User, pk=pk, role__in=[User.Role.STUDENT, User.Role.LEARNER])
    form = StudentNotesForm(request.POST or None, instance=student)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Saved.")
        return redirect("student_detail", pk=pk)
    return render(request, "accounts/student_detail.html", _student_context(student, form))


def _student_context(student, form) -> dict:
    return {
        "student": student,
        "form": form,
        "documents": student.documents.filter(archived=False)[:8],
        "decks": enrolled_decks(student),
        "stats_api_url": reverse("api_student_stats", args=[student.pk]),
        **student_schedule(student),
    }


@require_POST
@login_required
@tutor_required
def impersonate_start(request, pk):
    student = get_object_or_404(User, pk=pk, role__in=[User.Role.STUDENT, User.Role.LEARNER])
    if not Impersonation.can_start(request.user, student):
        raise PermissionDenied
    Impersonation.start(request, student)
    messages.info(request, f"You're now viewing the site as {student.name}.")
    return redirect("home")


@require_POST
@login_required
def impersonate_stop(request):
    if not Impersonation.is_active(request):
        return redirect("home")
    student = request.user
    if Impersonation.stop(request) is None:
        return redirect("login")
    messages.success(request, f"Switched back from {student.name}.")
    return redirect("student_detail", pk=student.pk)


@login_required
def settings_view(request):
    form = SettingsForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Settings saved.")
        return redirect("settings")
    return render(request, "accounts/settings.html", {"form": form})


@login_required
def delete_account(request):
    """A learner deletes their own account, after typing their password."""
    reason = ONLY_THEY_CAN_DELETE if Impersonation.is_active(request) else why_not_deletable(request.user)
    form = DeleteAccountForm(request.user, request.POST or None)
    if request.method == "POST" and not reason and form.is_valid():
        delete_learner(request.user)
        logout(request)
        messages.success(request, "Your account and your details have been deleted.")
        return redirect("home")
    return render(request, "accounts/delete_account.html", {"form": form, "reason": reason})


@require_POST
@login_required
@tutor_required
def make_learner_a_student(request, pk):
    learner = get_object_or_404(User, pk=pk, role=User.Role.LEARNER)
    messages.success(request, take_on_learner(learner).message)
    return redirect("student_detail", pk=pk)


@require_POST
@login_required
@tutor_required
def resend_invite(request, pk):
    """A fresh "choose your password" link, for someone whose invitation ran out or got lost."""
    student = get_object_or_404(User, pk=pk, role__in=[User.Role.STUDENT, User.Role.LEARNER])
    if not student.email or student.has_usable_password():
        messages.error(request, f"{student.name} already has a password, or no email to send to.")
    elif send_invite(student):
        messages.success(request, f"Sent {student.name} a new link to choose a password. It works for 7 days.")
    else:
        messages.error(request, "The invitation email couldn't be sent. Check the email settings.")
    return redirect("student_detail", pk=pk)


STUDY_NEW = "/study/?mode=new"


def deck_picker(request):
    """Step 1 of "Start free": pick decks. Kept in the session only, until they sign up."""
    if request.user.is_authenticated:
        return redirect("home")
    data = request.POST if request.method == "POST" else None  # an empty submit still counts
    form = DeckPickForm(data, initial={"decks": _picked_or_default(request)})
    if request.method == "POST" and form.is_valid():
        DeckChoice(request).save([d.pk for d in form.cleaned_data["decks"]])
        FunnelCount.add(FunnelCount.Event.PICKED_DECKS)
        return redirect("study_preview")
    return render(request, "accounts/deck_picker.html", {"form": form, "decks": library_decks(), "chosen": _chosen(form)})


def _chosen(form) -> set[int]:
    """Ticked boxes: what they just sent (if the form came back), otherwise the starting picks."""
    if form.is_bound:
        return {int(pk) for pk in form.data.getlist("decks") if pk.isdigit()}
    return {d.pk for d in form.initial["decks"]}


def _picked_or_default(request):
    """The decks to show as chosen: their picks, or the default deck(s) (Hiragana)."""
    choice = DeckChoice(request)
    return choice.decks() if choice.exists() else Deck.objects.filter(is_library=True, is_default=True)


def signup(request):
    """A free flashcard account (no tutor needed), on its own page."""
    return _signup_page(request, "accounts/signup.html")


def study_preview(request):
    """Step 2 of "Start free": study the first few cards of their picks with no account
    (the free trial). Afterwards a sign-up pop-up saves that progress to a new account."""
    if not request.user.is_authenticated and not DeckChoice(request).exists():
        return redirect("deck_picker")
    page = _trial(request)
    trial = TrialCards(request)  # reads the session now: logging in can clear it (an old login in it)
    return _signup_page(request, "accounts/study_preview.html", on_signed_up=partial(_save_trial, trial=trial), **page)


def _trial(request) -> dict:
    decks = list(DeckChoice(request).decks())
    cards = TrialCards(request).pick(decks) if decks else []
    return {"trial_cards": [trial_card_json(c) for c in cards], "deck_names": ", ".join(d.title for d in decks),
            "start_url": reverse("deck_picker")}


def _save_trial(request, form, trial: TrialCards):
    learned = trial.save_to(request.user, form.cleaned_data["trial_answers"])
    if not learned:
        return _welcome(request, form)
    plural = "" if learned == 1 else "s"
    messages.success(request, f"Progress saved: {learned} card{plural} learned. They'll come back for review tomorrow.")
    return redirect("home")


def _welcome(request, form):
    messages.success(request, "Welcome! Your decks are ready. Here are your first new cards.")
    return redirect(STUDY_NEW)


def _signup_page(request, template: str, on_signed_up=_welcome, **extra):
    if request.user.is_authenticated:
        return redirect("home")
    form = LearnerSignupForm(request.POST or None)
    if request.method == "POST" and form.is_valid() and _take_signup(request, form):
        return on_signed_up(request, form)
    _limit_taken_email_answers(request, form)
    return render(request, template, {**_signup_context(request, form), **extra})


def _limit_taken_email_answers(request, form) -> None:
    if form.is_bound and form.email_taken and not TAKEN_EMAIL_ANSWERS.allows(request):
        form.errors.pop("email")
        form.add_error(None, TOO_MANY)


def _signup_context(request, form) -> dict:
    return {"form": form, "decks": _picked_or_default(request), "picked": DeckChoice(request).exists(),
            "login_then_study": reverse("login") + "?" + urlencode({"next": STUDY_NEW})}


def _take_signup(request, form) -> bool:
    """Bots are quietly shown the form again; too many sign-ups from one connection are refused."""
    if form.is_bot():
        return False
    if not SIGNUPS.allows(request):
        form.add_error(None, TOO_MANY)
        return False
    return _create_account(request, form)


def _create_account(request, form) -> bool:
    try:
        sign_up(request, form.cleaned_data)
    except IntegrityError:  # someone signed up with the same email a moment earlier
        form.add_error("email", forms.ValidationError(EMAIL_TAKEN, code="taken"))
        return False
    return True
