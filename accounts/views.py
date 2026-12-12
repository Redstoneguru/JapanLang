from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from dashboard.stats import students_overview
from flashcards.services import enrolled_decks
from scheduling.models import Prospect
from scheduling.prospects import convert_prospect
from scheduling.summary import student_schedule

from .forms import SettingsForm, StudentCreateForm, StudentNotesForm
from .impersonation import Impersonation
from .invites import send_invite
from .models import User
from .usernames import suggest_username
from .permissions import tutor_required


@login_required
@tutor_required
def student_list(request):
    students = User.objects.filter(role=User.Role.STUDENT).order_by("-is_active", "display_name", "username")
    prospect = _prospect_from(request)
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
    student = get_object_or_404(User, pk=pk, role=User.Role.STUDENT)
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
    student = get_object_or_404(User, pk=pk, role=User.Role.STUDENT)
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
