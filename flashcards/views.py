from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from . import services
from .limits import TOO_MANY_DECKS, may_make_deck
from .models import CardNote, Deck, DeckEnrollment, StudySession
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
        elif deck.owner and deck.owner.role == deck.owner.Role.STUDENT:
            students.append(item)  # the tutor sees decks their students made (not every free learner's)
    return render(
        request, "flashcards/deck_list.html", {"mine": mine, "available": available, "students": students}
    )


@login_required
def deck_new(request):
    if not may_make_deck(request.user):
        messages.error(request, TOO_MANY_DECKS)
        return redirect("deck_list")
    if request.method == "POST":
        deck = _create_deck(request)
        DeckEnrollment.enroll(request.user, deck)
        return redirect("deck_edit", pk=deck.pk)
    return render(request, "flashcards/deck_new.html")


def _create_deck(request) -> Deck:
    post = request.POST
    return Deck.objects.create(
        title=post.get("title", "").strip() or "Untitled deck", description=post.get("description", "").strip(),
        category=post.get("category", "").strip(), owner=request.user,
        is_library=request.user.is_tutor and post.get("is_library") == "on",
    )


def _get_visible(request, pk):
    return get_object_or_404(Deck.objects.visible_to(request.user), pk=pk)


@login_required
def deck_detail(request, pk):
    deck = _get_visible(request, pk)
    return render(request, "flashcards/deck_detail.html", _deck_context(request.user, deck))


def _deck_context(user, deck) -> dict:
    return {
        "deck": deck,
        "cards": _with_my_notes(user, deck.cards.filter(is_active=True)),
        "progress": deck_progress(deck, user),
        "enrolled": services.is_enrolled(user, deck),
        "due_everywhere": services.study_summary(user)["due"],
        "can_edit": deck.can_edit(user),
    }


def _with_my_notes(user, cards):
    """The cards as a list, each with `my_note`: the user's own note on it."""
    cards = list(cards)
    notes = CardNote.lookup(user, cards)
    for card in cards:
        card.my_note = notes.get(card.id, "")
    return cards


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
