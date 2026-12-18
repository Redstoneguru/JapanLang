from itertools import groupby

from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from accounts.models import User
from accounts.permissions import not_for_learners

from .models import Document


class DocumentForm(forms.ModelForm):
    class Meta:
        model = Document
        fields = ["title", "student", "lesson_date", "pinned"]
        widgets = {"lesson_date": forms.DateInput(attrs={"type": "date"})}
        labels = {"pinned": "Pin to top"}

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user and user.is_tutor:
            self.fields["student"].queryset = User.objects.filter(role=User.Role.STUDENT, is_active=True)
        else:
            del self.fields["student"]


@login_required
@not_for_learners
def document_list(request):
    user, q = request.user, request.GET.get("q", "").strip()
    student_id = _student_filter(request)
    show_archived = request.GET.get("archived") == "1"
    docs = list(_listed_documents(user, q, student_id, show_archived))
    students = User.objects.filter(role=User.Role.STUDENT).order_by("display_name", "username") if user.is_tutor else []
    return render(request, "documents/document_list.html", {
        "pinned": [d for d in docs if d.pinned], "groups": _by_month(d for d in docs if not d.pinned),
        "q": q, "students": students, "student_id": student_id, "show_archived": show_archived,
    })


def _student_filter(request) -> str:
    """The ?student= id, or "" when it isn't a number (a hand-typed ?student=abc is ignored)."""
    student_id = request.GET.get("student", "")
    return student_id if student_id.isdigit() else ""


def _listed_documents(user, q: str, student_id: str, archived: bool):
    docs = Document.objects.visible_to(user).select_related("student").filter(archived=archived)
    if q:
        docs = Document.search(docs, q)
    if user.is_tutor and student_id:
        docs = docs.filter(student_id=student_id)
    return docs


def _by_month(docs):
    def month_key(d):
        return (d.lesson_date or timezone.localtime(d.created_at).date()).strftime("%B %Y")

    return [(month, list(items)) for month, items in groupby(docs, key=month_key)]


@login_required
@not_for_learners
def document_new(request):
    user = request.user
    initial = {"lesson_date": timezone.localdate(), "title": f"Lesson – {timezone.localdate():%b %-d, %Y}"}
    if user.is_tutor and request.GET.get("student"):
        initial["student"] = request.GET["student"]
    form = DocumentForm(request.POST or None, user=user, initial=initial)
    if request.method == "POST" and form.is_valid():
        doc = form.save(commit=False)
        if not user.is_tutor:
            doc.student = user
        doc.created_by = user
        doc.save()
        return redirect("document_detail", pk=doc.pk)
    return render(request, "documents/document_form.html", {"form": form, "creating": True})


def _get_doc(request, pk):
    doc = get_object_or_404(Document.objects.select_related("student"), pk=pk)
    if not doc.can_access(request.user):
        raise PermissionDenied
    return doc


@login_required
@not_for_learners
def document_detail(request, pk):
    doc = _get_doc(request, pk)
    return render(request, "documents/document_detail.html", {"doc": doc})


@login_required
@not_for_learners
def document_settings(request, pk):
    doc = _get_doc(request, pk)
    form = DocumentForm(request.POST or None, instance=doc, user=request.user)
    if request.method == "POST" and form.is_valid():
        form.save()
        return redirect("document_detail", pk=doc.pk)
    return render(request, "documents/document_form.html", {"form": form, "doc": doc, "creating": False})


@login_required
@not_for_learners
@require_POST
def document_archive(request, pk):
    doc = _get_doc(request, pk)
    doc.archived = not doc.archived
    doc.save(update_fields=["archived", "updated_at"])
    return redirect("document_list")
