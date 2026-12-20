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

from config import bot_check
from dashboard.stats import students_overview
from flashcards.services import enrolled_decks
from leads.limits import RateLimit
from leads.showcase import library_decks
from leads.models import FunnelCount
from scheduling.feed import site_url
from scheduling.summary import student_schedule

from .deck_choice import DeckChoice
from .start_path import KANA, StartPath, default_decks, kana_reader_order, next_decks
from .deletion import CANCEL_YOUR_TRIAL, TutorDeletion, delete_account as delete_learner, trial_to_cancel, why_not_deletable
from .forms import EMAIL_TAKEN, DeckPickForm, DeleteAccountForm, LearnerSignupForm, SettingsForm, StudentNotesForm
from .impersonation import Impersonation
from .known_visitor import known_details
from .email_confirmation import send_confirmation
from .first_words import first_words
from .learner_lists import LIST_LIMIT, newest_learners
from .learners import sign_up
from .person_history import AccountHistory
from .models import User
from .permissions import tutor_required
from .student_accounts import EmailNotConfirmed, take_on_by_hand
from .trial_cards import MAX_SETS, TRIAL_SIZE, TrialCards, trial_card_json

SIGNUPS = RateLimit("learner-signups", per_hour=5)
# "There's already an account with this email" tells whoever sees it that the address is
# registered, so one connection only gets a few such answers an hour.
TAKEN_EMAIL_ANSWERS = RateLimit("signup-taken-email", per_hour=5)
TOO_MANY = "Sorry, too many sign-ups from your connection. Please try again later."
ONLY_THEY_CAN_DELETE = "You're viewing as this learner. Only they can delete their account."


@login_required
@tutor_required
def student_list(request):
    """Everyone who studies here. Students sign up themselves; the tutor makes confirmed learners students."""
    students = User.objects.filter(role=User.Role.STUDENT).order_by("-is_active", "display_name", "username")
    learners, learner_count = newest_learners()
    return render(request, "accounts/student_list.html", {
        "rows": students_overview(students), "learner_rows": students_overview(learners),
        "learner_count": learner_count, "learner_limit": LIST_LIMIT, "signup_url": site_url(reverse("signup")),
    })


@login_required
@tutor_required
def student_detail(request, pk):
    student = get_object_or_404(User, pk=pk, role__in=[User.Role.STUDENT, User.Role.LEARNER])
    form = StudentNotesForm(request.POST or None, instance=student)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _saved_message(student, form))
        return redirect("student_detail", pk=pk)
    return render(request, "accounts/student_detail.html", _student_context(student, form))


def _saved_message(student, form) -> str:
    """A changed email isn't proved yet, so the new address is sent a confirmation link."""
    if "email" not in form.changed_data or not student.email:
        return "Saved."
    if send_confirmation(student):
        return f"Saved. We've sent a confirmation link to {student.email}."
    return "Saved, but the confirmation email to the new address couldn't be sent. Check the email settings."


def _student_context(student, form) -> dict:
    return {
        "student": student,
        "form": form,
        "documents": student.documents.filter(archived=False)[:8],
        "decks": enrolled_decks(student),
        "stats_api_url": reverse("api_student_stats", args=[student.pk]),
        "history": AccountHistory(student),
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
    form = SettingsForm(request.POST or None, instance=request.user, needs_password=not Impersonation.is_active(request))
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, _own_settings_message(request.user, form))
        return redirect("settings")
    return render(request, "accounts/settings.html", {"form": form})


def _own_settings_message(user, form) -> str:
    """A new email gets a confirmation link, like the tutor changing it from the student's page."""
    if "email" not in form.changed_data:
        return "Settings saved."
    if send_confirmation(user):
        return f"Saved. We've sent a link to {user.email}: click it to confirm your new email."
    return "Saved, but we couldn't send the confirmation email. Please try “Resend it” in a few minutes."


@require_POST
@login_required
@tutor_required
def tutor_delete_user(request, pk):
    """The tutor deletes a student or learner who asked to be forgotten."""
    person = get_object_or_404(User, pk=pk, role__in=[User.Role.STUDENT, User.Role.LEARNER])
    reason = TutorDeletion.why_not_user(person)
    if reason:
        messages.error(request, reason)
        return redirect("student_detail", pk=pk)
    TutorDeletion.delete_user(person)
    messages.success(request, f"Deleted {person.name}'s account.")
    return redirect("student_list")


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
    trial = trial_to_cancel(request.user) if reason == CANCEL_YOUR_TRIAL else None
    return render(request, "accounts/delete_account.html", {"form": form, "reason": reason, "trial": trial})


@require_POST
@login_required
@tutor_required
def make_learner_a_student(request, pk):
    learner = get_object_or_404(User, pk=pk, role=User.Role.LEARNER)
    try:
        messages.success(request, take_on_by_hand(learner))
    except EmailNotConfirmed as e:
        messages.error(request, str(e))
    return redirect("student_detail", pk=pk)


STUDY_NEW = "/study/?mode=new"


def start(request):
    """Step 1 of "Start free": "Have you learned hiragana yet?" (accounts/start_path.py)."""
    if request.user.is_authenticated:
        return redirect("home")
    if request.method == "POST":
        return redirect(StartPath(request).take(request.POST.get("start", "")))
    return render(request, "accounts/start.html")


def deck_picker(request):
    """Every deck to choose from: for those who read some kana, or want to change their picks.
    Kept in the session only, until they sign up."""
    if request.user.is_authenticated:
        return redirect("home")
    knows_kana = request.GET.get("knows") == KANA
    data = request.POST if request.method == "POST" else None  # an empty submit still counts
    form = DeckPickForm(data, initial={"decks": _picked_or_default(request, knows_kana)})
    if request.method == "POST" and form.is_valid():
        DeckChoice(request).save([d.pk for d in form.cleaned_data["decks"]])
        FunnelCount.add(FunnelCount.Event.PICKED_DECKS)
        return redirect("study_preview")
    decks = kana_reader_order(library_decks()) if knows_kana else library_decks()
    return render(request, "accounts/deck_picker.html", {"form": form, "decks": decks,
                                                         "chosen": _chosen(form), "knows_kana": knows_kana})


def _chosen(form) -> set[int]:
    """Ticked boxes: what they just sent (if the form came back), otherwise the starting picks."""
    if form.is_bound:
        return {int(pk) for pk in form.data.getlist("decks") if pk.isdigit()}
    return {d.pk for d in form.initial["decks"]}


def _picked_or_default(request, knows_kana: bool = False):
    """The decks to show as chosen. Someone who reads some kana always starts with what comes
    after hiragana (Katakana), whatever they picked before; else their picks, else the default."""
    choice = DeckChoice(request)
    if knows_kana and next_decks().exists():
        return next_decks()
    if choice.exists():
        return choice.decks()
    return default_decks()


def signup(request):
    """A free flashcard account (no tutor needed), on its own page."""
    return _signup_page(request, "accounts/signup.html")


def study_preview(request):
    """Step 2 of "Start free": study the first few cards of their picks with no account
    (the free trial). Afterwards a sign-up pop-up saves that progress to a new account."""
    if not request.user.is_authenticated and not DeckChoice(request).exists():
        return redirect("start")
    page = _trial(request)
    trial = TrialCards(request)  # reads the session now: logging in can clear it (an old login in it)
    return _signup_page(request, "accounts/study_preview.html", on_signed_up=partial(_save_trial, trial=trial), **page)


def _trial(request) -> dict:
    decks = list(DeckChoice(request).decks())
    trial = TrialCards(request)
    cards = trial.pick(decks) if decks else []
    return {"trial_cards": [trial_card_json(c) for c in cards], "deck_names": ", ".join(d.title for d in decks),
            "start_url": reverse("start"), "first_words": first_words(), "trial_size": TRIAL_SIZE,
            "max_sets": MAX_SETS, "more_cards": trial.deck_has_more}


@require_POST
def trial_more(request):
    """"Keep going" after a set of trial cards. The tab opens the next set itself
    (static/js/trial_source.js); this only counts the tap."""
    FunnelCount.add(FunnelCount.Event.TRIAL_MORE_CARDS)
    return redirect("study_preview")


def _save_trial(request, form, trial: TrialCards):
    learned = trial.save_to(request.user, form.cleaned_data["trial_answers"])
    if trial.answered > TRIAL_SIZE:
        FunnelCount.add(FunnelCount.Event.SIGNED_UP_AFTER_MORE_CARDS)
    # No "Progress saved" message: the home page's Review tile says what was saved (flashcards/next_reviews.py).
    return redirect("home") if learned else _welcome(request, form)


def _welcome(request, form):
    """Straight to the first cards, with nothing above them: the cards say the decks are ready."""
    return redirect(STUDY_NEW)


def _signup_page(request, template: str, on_signed_up=_welcome, **extra):
    if request.user.is_authenticated:
        return redirect("home")
    form = LearnerSignupForm(request.POST or None, initial=_signup_initial(request))
    if request.method == "POST" and form.is_valid() and _take_signup(request, form):
        return on_signed_up(request, form)
    _limit_taken_email_answers(request, form)
    return render(request, template, {**_signup_context(request, form), **extra})


def _signup_initial(request) -> dict:
    """Name and email from a sign-up link the tutor emailed (accounts/signup_links.py), or
    else from the free trial they booked in this browser (accounts/known_visitor.py)."""
    from_link = {key: request.GET.get(key, "")[:150] for key in ("first_name", "email") if request.GET.get(key)}
    return from_link or known_details(request)


def _limit_taken_email_answers(request, form) -> None:
    if form.is_bound and form.email_taken and not TAKEN_EMAIL_ANSWERS.allows(request):
        form.errors.pop("email")
        form.add_error(None, TOO_MANY)


def _signup_context(request, form) -> dict:
    return {"form": form, "decks": _picked_or_default(request), "picked": DeckChoice(request).exists(),
            "login_then_study": reverse("login") + "?" + urlencode({"next": STUDY_NEW}),
            "known_identity": bool(form.initial.get("first_name") and form.initial.get("email"))}


def _take_signup(request, form) -> bool:
    """Bots are quietly shown the form again; too many sign-ups from one connection are refused."""
    if form.is_bot():
        return False
    if not bot_check.passes(request):
        form.add_error(None, bot_check.FAILED)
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
