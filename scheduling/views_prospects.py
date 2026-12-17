"""The tutor's Prospects page: everyone who booked a free trial, and what happened next."""

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.deletion import TutorDeletion
from accounts.person_history import ProspectExtras
from accounts.signup_links import ProspectAccount, send_signup_link
from accounts.student_accounts import EmailNotConfirmed, link_trials, take_on_learner
from config.email_config import email_is_set_up

from .email_preview import all_previews
from .forms import ProspectForm
from .models import Lesson, Prospect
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
    return render(request, "scheduling/prospect_detail.html", _detail_context(prospect, form))


def _detail_context(prospect, form) -> dict:
    path = ProspectAccount(prospect)
    trials = prospect.lessons.exclude(status=Lesson.Status.PENDING).order_by("-start")
    extras = ProspectExtras(prospect, path.account)
    return {"prospect": prospect, "form": form, "trials": trials, "path": path, "extras": extras}


def _prospect(pk):
    return get_object_or_404(confirmed_prospects(timezone.now()), pk=pk, student__isnull=True)


@require_POST
@tutor_page
def prospect_make_student(request, pk):
    """Their own, confirmed account becomes a student account and gets their trial bookings."""
    prospect = _prospect(pk)
    path = ProspectAccount(prospect)
    if path.state != ProspectAccount.READY:
        messages.error(request, "They need their own account, with a confirmed email, before they can be a student.")
        return redirect("prospect_detail", pk=pk)
    return _make_student(request, path.account, prospect)


def _make_student(request, account, prospect):
    try:
        message = take_on_learner(account, prospect) if account.is_learner else _link(account, prospect)
    except EmailNotConfirmed as e:
        messages.error(request, str(e))
        return redirect("prospect_detail", pk=prospect.pk)
    messages.success(request, message)
    return redirect("student_detail", pk=account.pk)


def _link(student, prospect) -> str:
    link_trials(student, prospect)
    return f"Linked {prospect.name}'s trial lessons to {student.name}'s student account."


@require_POST
@tutor_page
def prospect_delete(request, pk):
    prospect = get_object_or_404(Prospect, pk=pk)
    reason = TutorDeletion.why_not_prospect(prospect)
    if reason:
        messages.error(request, reason)
        return redirect("prospect_detail", pk=pk)
    TutorDeletion.delete_prospect(prospect)
    messages.success(request, f"Deleted {prospect.name} and their trial history.")
    return redirect("prospect_list")


@require_POST
@tutor_page
def prospect_send_signup_link(request, pk):
    """No account yet: email them a link to make one. Confirming it makes them a student."""
    prospect = _prospect(pk)
    if send_signup_link(prospect):
        messages.success(request, f"Sent {prospect.name} a link to create their account. Once they've signed up "
                                  "and confirmed their email, they'll become a student automatically.")
    else:
        messages.error(request, "The email couldn't be sent. Check the email settings.")
    return redirect("prospect_detail", pk=pk)


@tutor_page
def email_previews(request):
    return render(request, "scheduling/email_previews.html", {
        "groups": all_previews(), "email_ready": email_is_set_up(),
    })
