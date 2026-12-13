from functools import partial

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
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
from scheduling.prospects import convert_prospect
from scheduling.summary import student_schedule

from .deck_choice import DeckChoice
from .forms import DeckPickForm, LearnerSignupForm, SettingsForm, StudentCreateForm, StudentNotesForm
from .impersonation import Impersonation
from .invites import send_invite
from .learners import learner_with_email, make_student, sign_up
from .models import User
from .permissions import tutor_required
from .trial_cards import TrialCards, trial_card_json
from .usernames import suggest_username

SIGNUPS = RateLimit("learner-signups", per_hour=5)


@login_required
@tutor_required
def student_list(request):
    students = User.objects.filter(role=User.Role.STUDENT).order_by("-is_active", "display_name", "username")
    prospect = _prospect_from(request)
    learner = learner_with_email(prospect.email) if prospect else None
    if learner:
        messages.info(request, f"{learner.name} already has a free flashcard account. Make them a student here.")
        return redirect("student_detail", pk=learner.pk)
    form = StudentCreateForm(request.POST or None, initial=_prospect_initial(prospect))
    if request.method == "POST" and form.is_valid():
        student = _create_student(form, prospect)
        messages.success(request, _created_message(student, form.cleaned_data["send_invite"]))
        return redirect("student_detail", pk=student.pk)
    context = {"rows": students_overview(students), "form": form, "prospect": prospect}
    return render(request, "accounts/student_list.html", context)


def _created_message(student, invite: bool) -> str:
    if not invite:
        return f"Created an account for {student.name}. Share their username and password with them."
    if send_invite(student):
        return f"Created an account for {student.name} and emailed them an invitation to choose a password."
    return f"Created an account for {student.name}, but the invitation email couldn't be sent. Check the email settings."


def _create_student(form, prospect):
    student = form.save()
    if prospect:
        convert_prospect(prospect, student)
    return student


def _prospect_from(request):
    """A prospect being turned into a student (from their trial lesson's page)."""
    pk = request.GET.get("prospect") or request.POST.get("prospect")
    return Prospect.objects.filter(pk=pk, student__isnull=True).first() if pk else None


def _prospect_initial(prospect):
    """Prefill the new-student form: a username made from the name they booked with (editable)."""
    if not prospect:
        return None
    return {"username": suggest_username(prospect.name, prospect.email), "email": prospect.email}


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


@require_POST
@login_required
@tutor_required
def make_learner_a_student(request, pk):
    learner = get_object_or_404(User, pk=pk, role=User.Role.LEARNER)
    make_student(learner)
    messages.success(request, f"{learner.name} is now a student. Their flashcard progress is kept.")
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
    return render(request, template, {**_signup_context(request, form), **extra})


def _signup_context(request, form) -> dict:
    return {"form": form, "decks": _picked_or_default(request), "picked": DeckChoice(request).exists(),
            "login_then_study": reverse("login") + "?" + urlencode({"next": STUDY_NEW})}


def _take_signup(request, form) -> bool:
    """Bots are quietly shown the form again; too many sign-ups from one connection are refused."""
    if form.is_bot():
        return False
    if not SIGNUPS.allows(request):
        form.add_error(None, "Sorry, too many sign-ups from your connection. Please try again later.")
        return False
    sign_up(request, form.cleaned_data)
    return True
