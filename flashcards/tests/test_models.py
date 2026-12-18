"""The flashcard models' own rules: who can edit a deck, enrolment, notes and session length."""

from datetime import timedelta

import pytest
from django.utils import timezone

from flashcards.models import CardNote, Deck, DeckEnrollment, Review, StudySession

from .helpers import EASY, FORGOT, GOT_IT, HARD, make_deck, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture
def mia():
    return make_user("mia")


def test_can_edit(mia):
    tutor, ben = make_user("sensei", role="tutor"), make_user("ben")
    library, mine = make_deck("Library", 0), make_deck("Mine", 0, owner=mia)
    assert [library.can_edit(u) for u in (mia, tutor)] == [False, True]
    assert [mine.can_edit(u) for u in (mia, ben, tutor)] == [True, False, True]


def test_superusers_count_as_the_tutor(mia):
    boss = make_user("boss", role="student", is_superuser=True)
    assert make_deck("Mine", 0, owner=mia).can_edit(boss) and Deck.objects.visible_to(boss).count() == 1


def test_enrolling_twice_keeps_one_row(mia):
    deck = make_deck("A", 0)
    DeckEnrollment.enroll(mia, deck)
    DeckEnrollment.enroll(mia, deck)
    assert DeckEnrollment.objects.count() == 1


def test_enrolling_again_reactivates_and_restamps(mia):
    deck = make_deck("A", 0, enroll=mia)
    DeckEnrollment.objects.update(active=False, added_at=timezone.now() - timedelta(days=9))
    enrollment = DeckEnrollment.enroll(mia, deck)
    assert enrollment.active and timezone.now() - enrollment.added_at < timedelta(minutes=1)


def test_enrolling_an_active_deck_keeps_its_place(mia):
    deck = make_deck("A", 0, enroll=mia)
    added = DeckEnrollment.objects.get().added_at
    assert DeckEnrollment.enroll(mia, deck).added_at == added


def test_new_accounts_get_only_default_library_decks():
    Deck.objects.create(title="Default", is_library=True, is_default=True)
    Deck.objects.create(title="Library", is_library=True)
    Deck.objects.create(title="Not library", is_library=False, is_default=True)
    newbie = make_user("newbie")
    assert list(DeckEnrollment.objects.filter(student=newbie).values_list("deck__title", flat=True)) == ["Default"]


@pytest.mark.parametrize("rating, correct", [(FORGOT, False), (HARD, True), (GOT_IT, True), (EASY, True)])
def test_review_correct(rating, correct):
    assert Review(rating=rating).correct is correct


def test_session_length_uses_the_end_time(mia):
    start = timezone.now() - timedelta(minutes=5)
    session = StudySession(student=mia, started_at=start, ended_at=start + timedelta(minutes=3))
    assert session.duration_seconds == 180


def test_an_unended_session_lasts_until_its_last_answer(mia):
    deck = make_deck("A", 1)
    start = timezone.now() - timedelta(minutes=10)
    session = StudySession.objects.create(student=mia, started_at=start)
    Review.objects.create(student=mia, card=deck.cards.get(), deck=deck, session=session, rating=3,
                          reviewed_at=start + timedelta(minutes=4))
    assert session.duration_seconds == 240


def test_a_session_with_no_answers_and_no_end_is_zero(mia):
    assert StudySession.objects.create(student=mia).duration_seconds == 0


def test_a_clock_skewed_end_is_never_negative(mia):
    start = timezone.now()
    assert StudySession(student=mia, started_at=start, ended_at=start - timedelta(seconds=30)).duration_seconds == 0


def test_save_for_trims_updates_and_deletes(mia):
    card = make_deck("A", 1).cards.get()
    assert CardNote.save_for(mia, card, "  first ") == "first"
    assert CardNote.save_for(mia, card, "second") == "second" and CardNote.objects.count() == 1
    assert CardNote.save_for(mia, card, "\n\t ") == "" and not CardNote.objects.exists()
    assert CardNote.save_for(mia, card, "") == ""


def test_lookup_returns_only_this_students_notes_for_these_cards(mia):
    deck = make_deck("A", 3)
    first, second, third = deck.cards.order_by("position")
    CardNote.save_for(mia, first, "mine")
    CardNote.save_for(mia, third, "not asked")
    CardNote.save_for(make_user("ben"), second, "ben's")
    assert CardNote.lookup(mia, [first, second]) == {first.pk: "mine"}
    assert CardNote.lookup(mia, []) == {}
