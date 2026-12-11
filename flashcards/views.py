from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import services
from .models import Deck, DeckEnrollment, StudySession
from .services import deck_progress


@login_required
def deck_list(request):
    """My decks (what the student is studying) and decks they can add."""
    user = request.user
    enrolled_ids = set(
        DeckEnrollment.objects.filter(student=user, active=True).values_list("deck_id", flat=True)
    )
    mine, available, students = [], [], []
    for deck in Deck.objects.visible_to(user).select_related("owner"):
        item = {"deck": deck, "enrolled": deck.id in enrolled_ids, **deck_progress(deck, user)}
        if item["enrolled"]:
            mine.append(item)
        elif deck.is_library or deck.owner_id == user.id:
            available.append(item)
        else:
            students.append(item)  # the tutor sees decks students made
    return render(
        request, "flashcards/deck_list.html", {"mine": mine, "available": available, "students": students}
    )


@login_required
def deck_new(request):
    if request.method == "POST":
        title = request.POST.get("title", "").strip() or "Untitled deck"
        deck = Deck.objects.create(
            title=title,
            description=request.POST.get("description", "").strip(),
            category=request.POST.get("category", "").strip(),
            owner=request.user,
            is_library=request.user.is_tutor and request.POST.get("is_library") == "on",
        )
        DeckEnrollment.enroll(request.user, deck)
        return redirect("deck_edit", pk=deck.pk)
    return render(request, "flashcards/deck_new.html")


def _get_visible(request, pk):
    return get_object_or_404(Deck.objects.visible_to(request.user), pk=pk)


@login_required
def deck_detail(request, pk):
    deck = _get_visible(request, pk)
    cards = deck.cards.filter(is_active=True)
    summary = services.study_summary(request.user)
    return render(
        request,
        "flashcards/deck_detail.html",
        {
            "deck": deck,
            "cards": cards,
            "progress": deck_progress(deck, request.user),
            "enrolled": services.is_enrolled(request.user, deck),
            "due_everywhere": summary["due"],
            "can_edit": deck.can_edit(request.user),
        },
    )


@login_required
def deck_edit(request, pk):
    deck = _get_visible(request, pk)
    if not deck.can_edit(request.user):
        raise PermissionDenied
    return render(request, "flashcards/deck_edit.html", {"deck": deck})


@login_required
@require_POST
def deck_delete(request, pk):
    deck = _get_visible(request, pk)
    if not deck.can_edit(request.user):
        raise PermissionDenied
    deck.delete()
    return redirect("deck_list")


@login_required
@require_POST
def deck_copy(request, pk):
    """Copy a library deck into a personal deck the student can edit."""
    source = _get_visible(request, pk)
    copy = Deck.objects.create(
        title=f"{source.title} (my copy)", description=source.description,
        category=source.category, owner=request.user, is_library=False,
    )
    copy.cards.bulk_create(
        [copy.cards.model(deck=copy, front=c.front, reading=c.reading, back=c.back, notes=c.notes, position=c.position)
         for c in source.cards.filter(is_active=True)]
    )
    DeckEnrollment.enroll(request.user, copy)
    # The copy replaces the original in My decks, so the same cards don't show up twice.
    if DeckEnrollment.objects.filter(student=request.user, deck=source, active=True).update(active=False):
        messages.info(request, f"“{source.title}” was swapped for your copy in My decks.")
    return redirect("deck_edit", pk=copy.pk)


@login_required
@require_POST
def deck_add(request, pk):
    deck = _get_visible(request, pk)
    DeckEnrollment.enroll(request.user, deck)
    messages.success(request, f"Added “{deck.title}” to My decks. Its cards will be mixed into your New and Review sessions.")
    nxt = _safe_next(request)
    return redirect(nxt) if nxt else redirect("deck_detail", pk=pk)


@login_required
@require_POST
def deck_remove(request, pk):
    deck = _get_visible(request, pk)
    DeckEnrollment.objects.filter(student=request.user, deck=deck).update(active=False)
    messages.success(request, f"Removed “{deck.title}” from My decks. Your progress is saved if you add it back.")
    return redirect(_safe_next(request) or "deck_list")


def _safe_next(request):
    nxt = request.POST.get("next")
    if nxt and url_has_allowed_host_and_scheme(nxt, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
        return nxt
    return None


def _study_page(request, mode, deck=None):
    return render(
        request,
        "flashcards/study.html",
        {"deck": deck, "mode": mode, "mode_label": StudySession.Mode(mode).label},
    )


@login_required
def study(request):
    """Combined New or Review session across all of My decks."""
    mode = request.GET.get("mode", StudySession.Mode.REVIEW)
    if mode not in (StudySession.Mode.NEW, StudySession.Mode.REVIEW):
        mode = StudySession.Mode.REVIEW
    return _study_page(request, mode)


@login_required
def deck_practice(request, pk):
    return _study_page(request, StudySession.Mode.PRACTICE, _get_visible(request, pk))
