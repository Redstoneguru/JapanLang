from django.contrib import messages
from django.db.models import Q
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from accounts.models import User

from . import services
from .forms import DeckForm
from .limits import TOO_MANY_DECKS, may_make_deck
from .models import CardNote, Deck, DeckEnrollment, StudySession
from .services import deck_progress
from .write_limits import TOO_FAST, allows_write


@login_required
def deck_list(request):
    """My decks (what the student is studying) and decks they can add."""
    user = request.user
    enrolled_ids = set(DeckEnrollment.objects.filter(student=user, active=True).values_list("deck_id", flat=True))
    shelves = {"mine": [], "available": [], "students": []}
    for deck in _listed_decks(user).select_related("owner"):
        enrolled = deck.id in enrolled_ids
        shelves[_shelf(deck, user, enrolled)].append({"deck": deck, "enrolled": enrolled, **deck_progress(deck, user)})
    return render(request, "flashcards/deck_list.html", shelves)


def _shelf(deck, user, enrolled: bool) -> str:
    """Which list the deck goes in. _listed_decks only lets through the tutor's students' decks,
    not every free learner's, so whatever isn't mine or available is a student's."""
    if enrolled:
        return "mine"
    return "available" if deck.is_library or deck.owner_id == user.id else "students"


def _listed_decks(user):
    """The decks the Decks page can show. For the tutor that leaves out free learners' own
    decks, which it never lists: working out each one's progress made the page slower with every sign-up."""
    decks = Deck.objects.visible_to(user)
    if not user.is_tutor:
        return decks
    return decks.filter(Q(is_library=True) | Q(owner=user) | Q(owner__role=User.Role.STUDENT))


@login_required
def deck_new(request):
    if not may_make_deck(request.user):
        messages.error(request, TOO_MANY_DECKS)
        return redirect("deck_list")
    form = DeckForm(request.POST if request.method == "POST" else None)
    if request.method == "POST" and form.is_valid() and _may_write_deck(request, form):
        deck = form.save_for(request.user, library=request.POST.get("is_library") == "on")
        DeckEnrollment.enroll(request.user, deck)
        return redirect("deck_edit", pk=deck.pk)
    return render(request, "flashcards/deck_new.html", {"form": form})


def _may_write_deck(request, form) -> bool:
    """New decks count towards the account's hourly limit (flashcards/write_limits.py)."""
    if allows_write(request.user, "decks"):
        return True
    form.add_error(None, TOO_FAST)
    return False


def _get_visible(request, pk):
    return get_object_or_404(Deck.objects.visible_to(request.user), pk=pk)


@login_required
def deck_detail(request, pk):
    deck = _get_visible(request, pk)
    return render(request, "flashcards/deck_detail.html", {**_deck_context(request.user, deck), "back": _back_link(request)})


def _back_link(request) -> dict:
    """Back to the home page when the deck was opened from it (?from=home), else to Decks.
    `query` carries that on through Extra practice and back to the deck."""
    query = _from_home(request)
    if query:
        return {"label": "Home", "url": reverse("home"), "query": query}
    return {"label": "Decks", "url": reverse("deck_list"), "query": ""}


def _from_home(request) -> str:
    return "?from=home" if request.GET.get("from") == "home" else ""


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
    deck.remove()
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


def _study_page(request, mode, deck=None, **extra):
    return render(
        request,
        "flashcards/study.html",
        {"deck": deck, "mode": mode, "mode_label": StudySession.Mode(mode).label, **extra},
    )


def _new_after_reviews(student, mode) -> int:
    """New cards waiting once a Review session ends: its end box offers them next."""
    return services.study_summary(student)["new"] if mode == StudySession.Mode.REVIEW else 0


def _reviews_just_done(request, mode) -> int:
    """A New session that a Review session ran straight on into (?reviewed=12, from
    static/js/study.js) says so on its first card. Anything else: 0."""
    raw = request.GET.get("reviewed", "")
    if mode != StudySession.Mode.NEW or not raw.isdigit():
        return 0
    return min(int(raw), 9999)


@login_required
def study(request):
    """Combined New or Review session across all of My decks."""
    mode = request.GET.get("mode", StudySession.Mode.REVIEW)
    if mode not in (StudySession.Mode.NEW, StudySession.Mode.REVIEW):
        mode = StudySession.Mode.REVIEW
    return _study_page(request, mode, new_next=_new_after_reviews(request.user, mode),
                       reviews_done=_reviews_just_done(request, mode))


@login_required
def deck_practice(request, pk):
    return _study_page(request, StudySession.Mode.PRACTICE, _get_visible(request, pk), deck_query=_from_home(request))
