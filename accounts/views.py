from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from dashboard.stats import students_overview
from flashcards.services import enrolled_decks

from .forms import SettingsForm, StudentCreateForm, StudentNotesForm
from .models import User
from .permissions import tutor_required


@login_required
@tutor_required
def student_list(request):
    students = User.objects.filter(role=User.Role.STUDENT).order_by("-is_active", "display_name", "username")
    form = StudentCreateForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        student = form.save()
        messages.success(request, f"Created an account for {student.name}. Share their username and password with them.")
        return redirect("student_detail", pk=student.pk)
    return render(request, "accounts/student_list.html", {"rows": students_overview(students), "form": form})


@login_required
@tutor_required
def student_detail(request, pk):
    student = get_object_or_404(User, pk=pk, role=User.Role.STUDENT)
    form = StudentNotesForm(request.POST or None, instance=student)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Saved.")
        return redirect("student_detail", pk=pk)
    documents = student.documents.filter(archived=False)[:8]
    decks = enrolled_decks(student)
    return render(
        request,
        "accounts/student_detail.html",
        {
            "student": student,
            "form": form,
            "documents": documents,
            "decks": decks,
            "stats_api_url": reverse("api_student_stats", args=[student.pk]),
        },
    )


@login_required
def settings_view(request):
    form = SettingsForm(request.POST or None, instance=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Settings saved.")
        return redirect("settings")
    return render(request, "accounts/settings.html", {"form": form})
