from django.db import IntegrityError
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from accounts.impersonation import Impersonation
from dashboard.stats import current_streak
from leads.nudges import Nudges
from scheduling.zones import remember_zone

from . import services
from .card_saving import DeckCardSaver
from .learning_progress import progress_after
from .limits import require_card_room, require_deck_room
from .write_limits import require_write_room
from .models import Card, CardNote, CardState, Deck, DeckEnrollment, Review, StudySession
from .serializers import (
    CardNoteSerializer, CardSerializer, DeckSerializer, ReviewInSerializer, SessionEndSerializer,
    StudyCardSerializer, StudyStartSerializer,
)


class DeckViewSet(viewsets.ModelViewSet):
    serializer_class = DeckSerializer

    def get_queryset(self):
        return (
            Deck.objects.visible_to(self.request.user)
            .select_related("owner")
            .annotate(card_count=Count("cards", filter=Q(cards__is_active=True)))
        )

    def perform_create(self, serializer):
        require_deck_room(self.request.user)
        require_write_room(self.request.user, "decks")
        deck = serializer.save(owner=self.request.user)
        DeckEnrollment.enroll(self.request.user, deck)  # your own decks go straight into My decks

    def _require_edit(self, deck):
        if not deck.can_edit(self.request.user):
            raise PermissionDenied("You can't edit this deck.")

    def perform_update(self, serializer):
        self._require_edit(serializer.instance)
        serializer.save()

    def perform_destroy(self, instance):
        self._require_edit(instance)
        instance.remove()

    @action(detail=True, methods=["get", "put"])
    def cards(self, request, pk=None):
        """GET: the deck's cards. PUT: save the whole card list from the editor
        (existing ids are updated, new rows created, missing ones removed: flashcards/card_saving.py)."""
        deck = self.get_object()
        if request.method == "PUT":
            self._save_cards(deck, request)
        return Response(CardSerializer(deck.cards.filter(is_active=True), many=True).data)

    def _save_cards(self, deck, request):
        self._require_edit(deck)
        serializer = CardSerializer(data=request.data, many=True)
        serializer.is_valid(raise_exception=True)
        require_card_room(request.user, len(serializer.validated_data))
        require_write_room(request.user, "card-saves")
        DeckCardSaver(deck).save(serializer.validated_data)

    @action(detail=True, methods=["get"])
    def progress(self, request, pk=None):
        return Response(services.deck_progress(self.get_object(), request.user))

    @action(detail=True, methods=["post", "delete"])
    def enroll(self, request, pk=None):
        """POST: add the deck to My decks. DELETE: remove it (progress is kept)."""
        deck = self.get_object()
        if request.method == "POST":
            DeckEnrollment.enroll(request.user, deck)
        else:
            DeckEnrollment.objects.filter(student=request.user, deck=deck).update(active=False)
        return Response({"enrolled": request.method == "POST"})


@api_view(["GET"])
def study_summary(request):
    """Counts for the home screen's Review and New buttons."""
    return Response(services.study_summary(request.user))


def _practice_deck(user, deck_id):
    return get_object_or_404(Deck.objects.visible_to(user), pk=deck_id) if deck_id else None


@api_view(["POST"])
def start_study(request):
    """Start a session. mode: 'review' or 'new' (all of My decks), or 'practice' with a deck id."""
    data = StudyStartSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    mode, deck = data.validated_data["mode"], _practice_deck(request.user, data.validated_data.get("deck"))
    _remember_zone(request, data.validated_data["time_zone"])
    require_write_room(request.user, "study-starts")
    try:
        session, cards = services.build_queue(request.user, mode, deck)
    except services.StudyModeUnavailable as e:
        return Response({"detail": str(e)}, status=status.HTTP_400_BAD_REQUEST)
    return Response({"session": session.id, "mode": mode, "cards": _study_cards(request.user, cards)})


def _remember_zone(request, name: str) -> None:
    """Keep the student's time zone current (they may travel), so their day starts at 4am
    where they are. Not while the tutor is viewing as them: that browser is the tutor's."""
    if not Impersonation.is_active(request):
        remember_zone(request.user, name)


def _study_cards(user, cards) -> list:
    """The cards to study, each with the student's own note on it."""
    return StudyCardSerializer(cards, many=True, context={"notes": CardNote.lookup(user, cards)}).data


@api_view(["PUT"])
def card_note(request, pk):
    """Save the student's own note on a card (empty text deletes it)."""
    card = get_object_or_404(Card, pk=pk, is_active=True, deck__in=Deck.objects.visible_to(request.user))
    data = CardNoteSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    return Response({"text": CardNote.save_for(request.user, card, data.validated_data["text"])})


@api_view(["POST"])
def create_review(request):
    """Saves one answer. An answer sent again with the same client_id (a retry after a lost
    reply) isn't saved twice: the first copy is returned."""
    data = ReviewInSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    review = _already_saved(request.user, data.validated_data.get("client_id"))
    if review is None:
        require_write_room(request.user, "reviews")
        review = _save_answer(request.user, data.validated_data)
    return Response(_answer_json(review), status=status.HTTP_201_CREATED)


def _already_saved(user, client_id) -> Review | None:
    return Review.objects.filter(student=user, client_id=client_id).first() if client_id else None


def _save_answer(user, v: dict) -> Review:
    card = get_object_or_404(Card.objects.select_related("deck"), pk=v["card"])
    if not Deck.objects.visible_to(user).filter(pk=card.deck_id).exists():
        raise PermissionDenied
    session = StudySession.objects.filter(pk=v["session"], student=user).first() if v.get("session") else None
    record = services.record_practice if session and session.mode == StudySession.Mode.PRACTICE else services.record_review
    try:
        return record(user, card, v["rating"], v.get("response_ms"), session, v["reading_shown"], client_id=v.get("client_id"))
    except IntegrityError:  # the same answer's retry arrived while the first was being saved
        return _already_saved(user, v.get("client_id"))


def _answer_json(review: Review) -> dict:
    """The saved answer. In a New session also the card's progress, for its dots."""
    reply = {"id": review.id, "correct": review.correct, "interval_days": review.interval_after,
             "requeue": comes_back_this_session(review.session, review)}
    if review.session and review.session.mode == StudySession.Mode.NEW:
        reply["progress"] = progress_after(review)
    return reply


def comes_back_this_session(session, review) -> bool:
    """Should the study page show this card again later in the same session?

    New:      yes while the card is still being learned, so a new card is seen until
              it's had two "Got it"s in a row. (Not "due within minutes": a card learned
              just before 4am is due at 4am, the next study day, and is done.)
    Review:   yes after a "Forgot", until it's answered correctly. Each answer goes to
              FSRS, so the "Got it" that ends it takes the card out of relearning.
    Practice: yes after a "Forgot" (practice never changes the schedule).
    """
    if session is None:
        return False
    if session.mode == StudySession.Mode.NEW:
        return _still_learning(review)
    return not review.correct


def _still_learning(review) -> bool:
    states = CardState.objects.filter(student_id=review.student_id, card_id=review.card_id)
    return states.filter(fsrs_state=CardState.FSRSState.LEARNING).exists()


@api_view(["POST"])
def end_session(request, pk):
    data = SessionEndSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    session = get_object_or_404(StudySession, pk=pk, student=request.user)
    if not session.ended_at:
        session.ended_at = timezone.now()
        session.save(update_fields=["ended_at"])
    finished = data.validated_data["finished"]
    reply = {"ok": True, "duration_seconds": round(session.duration_seconds), "nudge": _finish_nudge(request, finished)}
    if finished:  # the results on screen show the streak (static/js/session_results.js)
        reply["streak"] = current_streak(request.user, timezone.now())
    return Response(reply)


def _finish_nudge(request, finished: bool) -> dict | None:
    """Only for a session they finished (the summary is on screen), not one left half-way."""
    if not finished:
        return None
    nudge = Nudges.for_request(request).at_session_end()
    return nudge.as_json() if nudge else None
