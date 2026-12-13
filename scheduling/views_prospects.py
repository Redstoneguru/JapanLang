"""The tutor's Prospects page: everyone who booked a free trial, and what happened next."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone

from config.email_config import email_is_set_up

from .email_preview import all_previews
from .forms import ProspectForm
from .models import Lesson
from .prospect_table import ProspectTable
from .prospects import confirmed_prospects
from .views_tutor import tutor_page


@tutor_page
def prospect_list(request):
    table = ProspectTable(timezone.now())
    return render(request, "scheduling/prospect_list.html", {"rows": table.rows(), "filters": table.filters()})


@tutor_page
def prospect_detail(request, pk):
    prospect = get_object_or_404(confirmed_prospects(timezone.now()), pk=pk)
    form = ProspectForm(request.POST or None, instance=prospect)
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Saved.")
        return redirect("prospect_detail", pk=pk)
    trials = prospect.lessons.exclude(status=Lesson.Status.PENDING).order_by("-start")
    return render(request, "scheduling/prospect_detail.html", {"prospect": prospect, "form": form, "trials": trials})


@tutor_page
def email_previews(request):
    return render(request, "scheduling/email_previews.html", {
        "groups": all_previews(), "email_ready": email_is_set_up(),
    })
