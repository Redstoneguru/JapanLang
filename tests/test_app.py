import asyncio
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo
from unittest.mock import patch

import pytest
from channels.testing import WebsocketCommunicator
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client
from django.utils import timezone
from pycrdt import Doc, Text, create_sync_message, create_update_message, handle_sync_message

from documents.consumers import ydoc_to_text
from documents.models import Document
from flashcards import services, srs
from flashcards.models import Card, CardNote, CardState, Deck, Review, StudySession
from flashcards.services import enrolled_decks, study_summary

User = get_user_model()
pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def tutor():
    return User.objects.create_user("sensei", password="pw-12345-x", role="tutor", display_name="Sensei")


@pytest.fixture
def student():
    return User.objects.create_user("aiko", password="pw-12345-x", role="student", display_name="Aiko")


@pytest.fixture
def other_student():
    return User.objects.create_user("ben", password="pw-12345-x", role="student")


@pytest.fixture
def library():
    call_command("seed_decks", stdout=open("/dev/null", "w"))
    return Deck.objects.get(title="Hiragana")


def client_for(user):
    c = Client()
    c.force_login(user)
    return c


@pytest.fixture(autouse=True)
def no_fuzz(settings):
    settings.FSRS_FUZZ = False  # deterministic intervals in tests


def at(when):
    """Pretend 'now' is `when` inside the review code."""
    return patch("flashcards.services.timezone.now", return_value=when)


def review_at(student, card, rating, when):
    with at(when):
        return services.record_review(student, card, rating, response_ms=2000)


# ---------- FSRS scheduling (two buttons: Forgot=1, Got it=3) ----------
def test_fsrs_two_button_progression(student, library):
    card = library.cards.first()
    t = timezone.now()
    r = review_at(student, card, 3, t)  # new card, Got it -> one more look in 10 minutes
    state = CardState.objects.get(student=student, card=card)
    assert state.fsrs_state == CardState.FSRSState.LEARNING
    assert r.interval_after * 86400 == pytest.approx(600, abs=1)

    t = state.due_at
    review_at(student, card, 3, t)  # Got it again -> graduates; due the next study day (from 4am)
    state.refresh_from_db()
    assert state.fsrs_state == CardState.FSRSState.REVIEW
    assert state.due_at == srs.next_study_day(t)
    gaps = [state.interval_days]
    for _ in range(3):  # keep getting it right -> gaps grow
        t = state.due_at
        review_at(student, card, 3, t)
        state.refresh_from_db()
        gaps.append(state.interval_days)
    assert gaps == sorted(gaps) and gaps[-1] > gaps[0] * 4
    stable = state.stability

    t = state.due_at
    lapse = review_at(student, card, 1, t)  # Forgot -> relearn in 10 min, memory weakens
    state.refresh_from_db()
    assert state.fsrs_state == CardState.FSRSState.RELEARNING
    assert state.lapses == 1 and state.reps == 0
    assert state.stability < stable
    assert lapse.interval_after * 86400 == pytest.approx(600, abs=1)
    assert 0 < lapse.retrievability <= 1  # FSRS's predicted recall before this review is logged


def test_difficulty_recovers_with_two_buttons(student, library):
    """The SM-2 'ease hell' problem: with only Forgot/Got it, SM-2 ease could only go down.
    FSRS difficulty comes back down as the student keeps getting the card right."""
    card = library.cards.first()
    t = timezone.now()
    for rating in (1, 1, 3, 3):
        review_at(student, card, rating, t)
        t = CardState.objects.get(student=student, card=card).due_at
    peak = CardState.objects.get(student=student, card=card).difficulty
    for _ in range(8):
        review_at(student, card, 3, t)
        t = CardState.objects.get(student=student, card=card).due_at
    assert CardState.objects.get(student=student, card=card).difficulty < peak


def test_replay_rebuilds_same_schedule(student, library):
    cards = list(library.cards.all()[:3])
    t = timezone.now() - timedelta(days=60)
    pattern = {cards[0].id: [3, 3, 3, 1, 3, 3], cards[1].id: [1, 3, 3, 3], cards[2].id: [3, 3]}
    for card in cards:
        when = t
        for rating in pattern[card.id]:
            review_at(student, card, rating, when)
            when = CardState.objects.get(student=student, card=card).due_at
    live = {s.card_id: (s.stability, s.difficulty, s.fsrs_state, s.lapses, s.due_at) for s in CardState.objects.all()}

    CardState.objects.all().delete()
    call_command("rebuild_schedules", stdout=open("/dev/null", "w"))
    rebuilt = {s.card_id: (s.stability, s.difficulty, s.fsrs_state, s.lapses, s.due_at) for s in CardState.objects.all()}
    assert rebuilt.keys() == live.keys()
    for cid in live:
        assert rebuilt[cid][0] == pytest.approx(live[cid][0])
        assert rebuilt[cid][1] == pytest.approx(live[cid][1])
        assert rebuilt[cid][2:] == live[cid][2:]


def answer_in(c, card_id, session, rating):
    data = {"card": card_id, "session": session, "rating": rating}
    return c.post("/api/reviews/", data, content_type="application/json").json()["requeue"]


def test_new_cards_come_back_until_two_got_its(student, library):
    c = client_for(student)
    session = study(c, "new").json()
    first, second = session["cards"][0]["id"], session["cards"][1]["id"]
    assert answer_in(c, first, session["session"], 3) is True  # 1st Got it: shown again
    assert answer_in(c, first, session["session"], 3) is False  # 2nd Got it: done until tomorrow
    assert answer_in(c, second, session["session"], 1) is True  # Forgot: shown again
    assert answer_in(c, second, session["session"], 3) is True  # then needs two Got its in a row
    assert answer_in(c, second, session["session"], 3) is False


def test_review_sessions_repeat_a_forgotten_card_until_got_right(student, library):
    card = library.cards.first()
    learn_in_past(student, [card])
    c = client_for(student)
    session = study(c, "review").json()
    assert answer_in(c, card.id, session["session"], 1) is True  # Forgot: shown again
    state = CardState.objects.get(student=student, card=card)
    assert state.fsrs_state == CardState.FSRSState.RELEARNING
    assert answer_in(c, card.id, session["session"], 3) is False  # Got it: done for now
    state.refresh_from_db()
    assert state.fsrs_state == CardState.FSRSState.REVIEW and state.due_at > timezone.now()


def test_answers_outside_a_session_are_not_repeated(student, library):
    assert answer_in(client_for(student), library.cards.first().id, None, 1) is False


# ---------- the next study day ----------
@pytest.mark.parametrize("local_time, expected", [
    ("2027-01-04 21:00", "2027-01-05 04:00"),  # evening -> tomorrow morning
    ("2027-01-05 01:00", "2027-01-05 04:00"),  # after midnight still counts as the evening before
    ("2027-01-05 04:30", "2027-01-06 04:00"),  # after 4am is a new day
])
def test_next_study_day(settings, local_time, expected):
    settings.TIME_ZONE = "America/Los_Angeles"
    zone = ZoneInfo("America/Los_Angeles")
    when = datetime.fromisoformat(local_time).replace(tzinfo=zone).astimezone(UTC)
    result = srs.next_study_day(when)
    assert result == datetime.fromisoformat(expected).replace(tzinfo=zone) and result.tzinfo == UTC


def test_study_day_ignores_the_tutors_page_time_zone(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    when = datetime(2026, 3, 10, 20, 0, tzinfo=UTC)
    with timezone.override(ZoneInfo("Asia/Tokyo")):
        in_tokyo_page = srs.study_day_start(when)
    assert in_tokyo_page == srs.study_day_start(when)


def test_daily_new_limit_resets_at_4am(settings, student, library):
    settings.TIME_ZONE = "America/Los_Angeles"
    student.new_cards_per_day = 2
    student.save()
    zone = ZoneInfo("America/Los_Angeles")
    cards = list(library.cards.all()[:3])
    with at(datetime(2027, 1, 4, 23, 30, tzinfo=zone).astimezone(UTC)):  # Monday evening
        services.record_review(student, cards[0], 3)
        services.record_review(student, cards[1], 3)
    with at(datetime(2027, 1, 5, 1, 0, tzinfo=zone).astimezone(UTC)):  # 1am still counts as Monday
        assert services.new_allowance_today(student) == 0
    with at(datetime(2027, 1, 5, 4, 0, tzinfo=zone).astimezone(UTC)):  # a new study day
        assert services.new_allowance_today(student) == 2


# ---------- unfinished new cards stay in the New pile ----------
def start_cards(student, cards, when):
    """Show cards once in a New session on `when` and press Got it (not yet learned)."""
    with at(when):
        session = StudySession.objects.create(student=student, mode=StudySession.Mode.NEW)
        for card in cards:
            services.record_review(student, card, 3, session=session)


def test_unfinished_cards_never_go_to_review(student, library):
    cards = list(library.cards.all()[:2])
    start_cards(student, cards, timezone.now() - timedelta(days=2))
    c = client_for(student)
    assert study_summary(student)["due"] == 0 and study(c, "review").json()["cards"] == []
    assert services.deck_progress(library, student)["due"] == 0
    step_before = CardState.objects.get(student=student, card=cards[0]).step
    new_ids = {x["id"] for x in study(c, "new").json()["cards"]}
    assert {cards[0].id, cards[1].id} <= new_ids  # back in the New pile
    assert CardState.objects.get(student=student, card=cards[0]).step == step_before  # progress kept


def test_leftovers_count_towards_todays_limit(student, library):
    student.new_cards_per_day = 5
    student.save()
    leftovers = list(library.cards.all()[:2])
    start_cards(student, leftovers, timezone.now() - timedelta(days=1))
    c = client_for(student)
    assert study_summary(student)["new"] == 5
    session = study(c, "new").json()
    ids = [x["id"] for x in session["cards"]]
    assert len(ids) == 5 and {x.id for x in leftovers} <= set(ids)  # 2 leftovers + 3 fresh
    for card_id in ids:
        answer(c, card_id, session["session"], 3)
        answer(c, card_id, session["session"], 3)
    assert study_summary(student)["new"] == 0 and services.new_learned_today(student) == 5


def test_leftovers_beyond_the_limit_wait(student, library):
    student.new_cards_per_day = 2
    student.save()
    leftovers = list(library.cards.all()[:3])
    start_cards(student, leftovers, timezone.now() - timedelta(days=1))
    ids = [x["id"] for x in study(client_for(student), "new").json()["cards"]]
    assert len(ids) == 2 and set(ids) <= {x.id for x in leftovers}  # oldest first, no fresh ones
    assert study_summary(student)["limit_reached"] is False  # 2 places, 2 taken by leftovers


def test_finishing_a_card_later_the_same_day_counts_once(student, library):
    student.new_cards_per_day = 3
    student.save()
    c = client_for(student)
    session = study(c, "new").json()
    first = session["cards"][0]["id"]
    answer(c, first, session["session"], 3)  # then they leave
    again = study(c, "new").json()
    assert first in [x["id"] for x in again["cards"]] and len(again["cards"]) == 3
    answer(c, first, again["session"], 3)
    assert services.new_learned_today(student) == 1


def test_next_day_rule_only_for_new_cards(settings):
    """Graduating a new card -> next study day. Every other review -> FSRS's own date."""
    settings.TIME_ZONE = "America/Los_Angeles"
    scheduler = srs.get_scheduler(fuzz=False)
    card, when = srs.FSRSCard(), datetime(2027, 1, 5, 5, tzinfo=UTC)  # 9pm in Los Angeles
    for rating in (3, 3, 3, 1, 3):  # learn, review, forget, relearn
        fsrs_only, _ = scheduler.review_card(deepcopy(card), srs.Rating(rating), when)
        graduating = card.state == srs.State.Learning and fsrs_only.state == srs.State.Review
        card = srs.review(card, rating, when, scheduler=scheduler).card
        expected = srs.next_study_day(when) if graduating else fsrs_only.due
        assert card.due == expected, (rating, card.state)
        when = card.due


# ---------- seeding ----------
def test_seed_is_idempotent(library):
    call_command("seed_decks", stdout=open("/dev/null", "w"))
    assert Deck.objects.filter(is_library=True).count() == 5
    assert library.cards.count() == 71
    assert Deck.objects.get(title="Katakana").cards.filter(front="ア").exists()


# ---------- study flow ----------
def study(c, mode, deck=None):
    body = {"mode": mode} if deck is None else {"mode": mode, "deck": deck.pk}
    return c.post("/api/study/", body, content_type="application/json")


def answer(c, card_id, session, rating):
    return c.post("/api/reviews/", {"card": card_id, "session": session, "rating": rating},
                  content_type="application/json").json()


def learn_in_past(student, cards, days_ago=30):
    """Learn cards (two 'Got it's) long enough ago that they're due now."""
    t = timezone.now() - timedelta(days=days_ago)
    for card in cards:
        review_at(student, card, 3, t)
        review_at(student, card, 3, t + timedelta(minutes=10))


# ---------- My decks ----------
def test_new_students_start_with_hiragana(library):
    assert Deck.objects.get(title="Hiragana").is_default
    newbie = User.objects.create_user("chika", password="pw-12345-x", role="student")
    assert newbie.new_cards_per_day == 10
    assert list(enrolled_decks(newbie).values_list("title", flat=True)) == ["Hiragana"]


def test_existing_students_get_default_deck_when_seeding(student, library):
    # `student` was created before the decks existed; seeding enrolled them.
    assert list(enrolled_decks(student).values_list("title", flat=True)) == ["Hiragana"]


def test_add_and_remove_decks_keeps_progress(student, library):
    c = client_for(student)
    kata = Deck.objects.get(title="Katakana")
    assert c.post(f"/decks/{kata.pk}/add/").status_code == 302
    assert set(enrolled_decks(student).values_list("title", flat=True)) == {"Hiragana", "Katakana"}
    learn_in_past(student, list(kata.cards.all()[:2]))
    assert study_summary(student)["due"] == 2

    c.post(f"/decks/{kata.pk}/remove/")
    assert list(enrolled_decks(student).values_list("title", flat=True)) == ["Hiragana"]
    assert study_summary(student)["due"] == 0  # removed decks don't feed Review
    assert CardState.objects.filter(student=student, card__deck=kata).count() == 2  # progress kept
    c.post(f"/decks/{kata.pk}/add/")
    assert study_summary(student)["due"] == 2  # picks up where they left off

    # API equivalents (for a future app)
    assert c.delete(f"/api/decks/{kata.pk}/enroll/").json() == {"enrolled": False}
    assert c.get(f"/api/decks/{kata.pk}/").json()["enrolled"] is False


def test_own_decks_are_added_automatically(student, library):
    c = client_for(student)
    deck = c.post("/api/decks/", {"title": "My verbs"}, content_type="application/json").json()
    titles = set(enrolled_decks(student).values_list("title", flat=True))
    assert deck["id"] and titles == {"My verbs", "Hiragana"}


# ---------- combined New / Review ----------
def test_new_cards_mixed_evenly_across_decks(student, library):
    c = client_for(student)
    for title in ("Katakana", "Everyday Phrases"):
        c.post(f"/decks/{Deck.objects.get(title=title).pk}/add/")
    data = study(c, "new").json()
    assert len(data["cards"]) == 10  # the student's daily limit, across all decks
    per_deck = {}
    for card in data["cards"]:
        per_deck[card["deck_title"]] = per_deck.get(card["deck_title"], 0) + 1
    assert sorted(per_deck.values()) == [3, 3, 4]  # as even as 10 / 3 allows
    # Within each deck, cards come in the deck's own order (あ, い, う...).
    hira = [x["front"] for x in data["cards"] if x["deck_title"] == "Hiragana"]
    assert sorted(hira, key=lambda f: list(library.cards.values_list("front", flat=True)).index(f)) == \
        list(library.cards.order_by("position").values_list("front", flat=True)[: len(hira)])


def test_daily_new_limit_is_shared_and_configurable(student, library):
    c = client_for(student)
    c.post(f"/decks/{Deck.objects.get(title='Katakana').pk}/add/")
    data = study(c, "new").json()
    for x in data["cards"][:6]:
        answer(c, x["id"], data["session"], 3)
        answer(c, x["id"], data["session"], 3)  # two Got its: learned
    assert study_summary(student)["new"] == 4  # 10 - 6, regardless of which deck they came from
    assert len(study(c, "new").json()["cards"]) == 4

    # Practice or re-answering a card doesn't use up the allowance; only first sightings do.
    answer(c, data["cards"][0]["id"], data["session"], 3)
    assert study_summary(student)["new"] == 4

    r = c.post("/settings/", {"email": student.email or "kai@example.com", "current_password": "pw-12345-x",
                              "new_cards_per_day": 30})
    assert r.status_code == 302
    student.refresh_from_db()
    assert student.new_cards_per_day == 30 and study_summary(student)["new"] == 24
    c.post("/settings/", {"email": student.email or "kai@example.com", "new_cards_per_day": 0})
    assert study(c, "new").json()["cards"] == []  # 0 pauses new cards
    assert "new cards are paused" in c.get("/").content.decode()
    assert c.post("/settings/", {"email": student.email or "kai@example.com", "new_cards_per_day": 500}).status_code == 200  # rejected


def test_review_mixes_all_decks(student, library):
    c = client_for(student)
    kata = Deck.objects.get(title="Katakana")
    c.post(f"/decks/{kata.pk}/add/")
    hira_cards, kata_cards = list(library.cards.all()[:3]), list(kata.cards.all()[:2])
    learn_in_past(student, hira_cards + kata_cards)
    due = study(c, "review").json()
    assert {x["id"] for x in due["cards"]} == {x.id for x in hira_cards + kata_cards}
    assert {x["deck_title"] for x in due["cards"]} == {"Hiragana", "Katakana"}
    assert all(not x["is_new"] for x in due["cards"])
    # Due cards never show up as New.
    assert not {x["id"] for x in study(c, "new").json()["cards"]} & {x["id"] for x in due["cards"]}
    home = c.get("/").content.decode()
    assert "?mode=review" in home and "5 reviews" in home


def test_study_session_records_reviews(student, library):
    c = client_for(student)
    data = study(c, "new").json()
    first = data["cards"][0]
    assert answer(c, first["id"], data["session"], 1)["requeue"] is True
    answer(c, first["id"], data["session"], 3)
    state = CardState.objects.get(student=student, card_id=first["id"])
    assert state.total_reviews == 2 and state.reps == 1
    assert Review.objects.filter(student=student, was_new=True).count() == 1
    assert c.post(f"/api/sessions/{data['session']}/end/").json()["ok"]


# ---------- extra practice ----------
def test_extra_practice_unlocks_after_all_reviews(student, library):
    c = client_for(student)
    kata = Deck.objects.get(title="Katakana")
    c.post(f"/decks/{kata.pk}/add/")
    hira_cards = list(library.cards.all()[:3])
    learn_in_past(student, hira_cards)
    learn_in_past(student, list(kata.cards.all()[:1]))

    assert study(c, "practice").status_code == 400  # needs a deck
    r = study(c, "practice", library)
    assert r.status_code == 400 and "due reviews" in r.json()["detail"]
    assert "Finish your 4 due reviews first" in c.get(f"/decks/{library.pk}/").content.decode()

    due = study(c, "review").json()
    for x in due["cards"]:
        answer(c, x["id"], due["session"], 3)
    practice = study(c, "practice", library)
    assert practice.status_code == 200
    assert {x["id"] for x in practice.json()["cards"]} == {x.id for x in hira_cards}  # this deck's learned cards
    assert "/practice/" in c.get(f"/decks/{library.pk}/").content.decode()
    # Only decks in My decks can be practised.
    phrases = Deck.objects.get(title="Everyday Phrases")
    assert study(c, "practice", phrases).status_code == 400


def test_extra_practice_does_not_change_schedule(student, library):
    c = client_for(student)
    card = library.cards.first()
    learn_in_past(student, [card])
    state = CardState.objects.get(student=student, card=card)
    state.due_at = timezone.now() + timedelta(days=5)  # not due, so practice is unlocked
    state.save()
    before = (state.stability, state.difficulty, state.due_at, state.total_reviews, state.lapses)

    session = study(c, "practice", library).json()["session"]
    assert answer(c, card.id, session, 1)["requeue"] is True  # missed practice cards come back
    assert answer(c, card.id, session, 3)["requeue"] is False

    state.refresh_from_db()
    assert (state.stability, state.difficulty, state.due_at, state.total_reviews, state.lapses) == before
    logged = Review.objects.filter(student=student, is_practice=True)
    assert logged.count() == 2 and logged.first().retrievability is not None
    assert c.get("/api/me/stats/").json()["summary"]["reviews_total"] == 4
    call_command("rebuild_schedules", stdout=open("/dev/null", "w"))
    state.refresh_from_db()
    assert state.total_reviews == 2 and state.lapses == 0


# ---------- reading hint (show the reading before flipping) ----------
def answer_with_hint(c, card_id, session, rating, reading_shown):
    body = {"card": card_id, "session": session, "rating": rating, "reading_shown": reading_shown}
    return c.post("/api/reviews/", body, content_type="application/json")


def test_review_records_whether_reading_was_shown(student, library):
    c = client_for(student)
    data = study(c, "new").json()
    first, second = data["cards"][0]["id"], data["cards"][1]["id"]
    assert answer_with_hint(c, first, data["session"], 3, True).status_code == 201
    answer(c, second, data["session"], 3)  # older clients don't send the field
    assert Review.objects.get(card_id=first).reading_shown is True
    assert Review.objects.get(card_id=second).reading_shown is False


def test_reading_hint_does_not_change_schedule(student, library):
    c = client_for(student)
    hinted, plain = list(library.cards.all()[:2])
    session = study(c, "new").json()["session"]
    answer_with_hint(c, hinted.id, session, 3, True)
    answer_with_hint(c, plain.id, session, 3, False)
    a, b = (CardState.objects.get(student=student, card=x) for x in (hinted, plain))
    assert (a.stability, a.difficulty, a.interval_days) == (b.stability, b.difficulty, b.interval_days)


def test_practice_records_whether_reading_was_shown(student, library):
    c = client_for(student)
    card = library.cards.first()
    learn_in_past(student, [card])
    CardState.objects.filter(student=student, card=card).update(due_at=timezone.now() + timedelta(days=5))
    session = study(c, "practice", library).json()["session"]
    assert answer_with_hint(c, card.id, session, 3, True).status_code == 201
    assert Review.objects.get(student=student, is_practice=True).reading_shown is True


def test_reading_shown_rejects_bad_values(student, library):
    c = client_for(student)
    card = library.cards.first()
    assert answer_with_hint(c, card.id, None, 3, "maybe").status_code == 400
    assert not Review.objects.exists()


def test_csv_export_includes_reading_shown(tutor, student, library):
    c = client_for(student)
    data = study(c, "new").json()
    answer_with_hint(c, data["cards"][0]["id"], data["session"], 3, True)
    header, row = client_for(tutor).get(f"/students/{student.pk}/reviews.csv").content.decode().splitlines()
    assert header.split(",")[-1] == "reading_shown"
    assert row.split(",")[-1] == "1"


def test_study_page_offers_reading_option(student, library):
    page = client_for(student).get("/study/?mode=new").content.decode()
    assert 'id="front-reading"' in page
    assert 'id="auto-reading"' in page and "Always show reading" in page
    assert "show-reading" not in page  # no button on the card: R key or the setting
    assert 'id="reverse"' not in page and "Show meaning first" not in page


# ---------- decks & permissions ----------
def test_student_deck_crud_and_permissions(student, other_student, library):
    c = client_for(student)
    deck = c.post("/api/decks/", {"title": "My verbs", "is_library": False}, content_type="application/json").json()
    cards = c.put(f"/api/decks/{deck['id']}/cards/", [
        {"front": "食べる", "reading": "たべる", "back": "to eat"},
        {"front": "飲む", "reading": "のむ", "back": "to drink"},
    ], content_type="application/json").json()
    assert len(cards) == 2
    # Removing a studied card deactivates it (keeps history); an unstudied one is deleted.
    services.record_review(student, Card.objects.get(pk=cards[1]["id"]), 3)
    c.put(f"/api/decks/{deck['id']}/cards/", [cards[0]], content_type="application/json")
    d = Deck.objects.get(pk=deck["id"])
    assert d.cards.count() == 2 and d.cards.filter(is_active=True).count() == 1

    # Students can't make library decks or edit them.
    r = c.post("/api/decks/", {"title": "x", "is_library": True}, content_type="application/json")
    assert r.status_code == 400
    assert c.put(f"/api/decks/{library.pk}/cards/", [], content_type="application/json").status_code == 403
    # Other students can't see a personal deck.
    assert client_for(other_student).get(f"/api/decks/{deck['id']}/").status_code == 404


def test_library_decks_cannot_be_copied_or_changed_by_students(student, library):
    c = client_for(student)
    assert c.post(f"/decks/{library.pk}/copy/").status_code == 404  # copying was removed
    page = c.get(f"/decks/{library.pk}/").content.decode()
    assert "Copy to my decks" not in page and "Edit cards" not in page and "can't be changed" in page
    assert c.get(f"/decks/{library.pk}/edit/").status_code == 403
    assert c.patch(f"/api/decks/{library.pk}/", {"title": "x"}, content_type="application/json").status_code == 403
    assert c.delete(f"/api/decks/{library.pk}/").status_code == 403
    assert not Deck.objects.filter(owner=student).exists()


def test_tutor_can_still_edit_library_decks(tutor, library):
    c = client_for(tutor)
    assert "Edit cards" in c.get(f"/decks/{library.pk}/").content.decode()
    assert c.patch(f"/api/decks/{library.pk}/", {"description": "Updated"},
                   content_type="application/json").status_code == 200


# ---------- personal card notes ----------
def save_note(c, card_id, text):
    return c.put(f"/api/cards/{card_id}/note/", {"text": text}, content_type="application/json")


def test_student_notes_on_library_cards(student, other_student, library):
    card = library.cards.filter(is_active=True).first()
    c = client_for(student)
    assert save_note(c, card.pk, "  Looks like a person  ").json() == {"text": "Looks like a person"}
    assert save_note(c, card.pk, "Edited").json() == {"text": "Edited"}
    assert CardNote.objects.get(student=student, card=card).text == "Edited"
    card.refresh_from_db()
    assert card.notes == ""  # the deck's own card is untouched
    assert "Edited" in c.get(f"/decks/{library.pk}/").content.decode()
    assert "Edited" not in client_for(other_student).get(f"/decks/{library.pk}/").content.decode()


def test_empty_note_deletes_it(student, library):
    card = library.cards.first()
    c = client_for(student)
    save_note(c, card.pk, "Something")
    assert save_note(c, card.pk, "   ").json() == {"text": ""}
    assert not CardNote.objects.exists()


def test_notes_come_with_study_cards(student, library):
    c = client_for(student)
    first = study(c, "new").json()["cards"][0]
    save_note(c, first["id"], "Mnemonic")
    cards = {x["id"]: x["my_note"] for x in study(c, "new").json()["cards"]}
    assert cards[first["id"]] == "Mnemonic" and list(cards.values()).count("") == len(cards) - 1


def test_notes_only_on_cards_you_can_see(student, other_student):
    private = Deck.objects.create(title="Secret", owner=other_student)
    card = private.cards.create(front="秘", back="secret")
    assert save_note(client_for(student), card.pk, "hi").status_code == 404
    assert Client().put(f"/api/cards/{card.pk}/note/", {"text": "x"},
                                content_type="application/json").status_code in (401, 403)


def test_note_length_is_limited(student, library):
    assert save_note(client_for(student), library.cards.first().pk, "x" * 2001).status_code == 400


# ---------- stats ----------
def test_stats_and_permissions(tutor, student, other_student, library):
    c = client_for(student)
    data = study(c, "new").json()
    card = data["cards"][0]["id"]
    for rating in (1, 1, 3, 1):
        c.post("/api/reviews/", {"card": card, "session": data["session"], "rating": rating, "response_ms": 3000},
               content_type="application/json")
    stats = client_for(tutor).get(f"/api/students/{student.pk}/stats/").json()
    assert stats["summary"]["reviews_window"] == 4
    assert stats["summary"]["streak"] == 1
    assert stats["hardest_cards"][0]["card_id"] == card
    assert stats["hardest_cards"][0]["again"] == 3
    assert stats["daily"][-1]["reviews"] == 4
    # Students can only see their own stats.
    assert client_for(other_student).get(f"/api/students/{student.pk}/stats/").status_code == 403
    assert c.get("/api/me/stats/").json()["summary"]["reviews_total"] == 4
    csv = client_for(tutor).get(f"/students/{student.pk}/reviews.csv")
    assert csv.status_code == 200 and csv.content.decode().count("\n") == 5


# ---------- pages render ----------
@pytest.mark.parametrize("who", ["tutor", "student"])
def test_pages_render(who, tutor, student, library):
    user = tutor if who == "tutor" else student
    doc = Document.objects.create(title="Lesson 1", student=student, created_by=tutor)
    c = client_for(user)
    urls = ["/", "/decks/", "/decks/new/", f"/decks/{library.pk}/", "/study/?mode=review", "/study/?mode=new",
            f"/decks/{library.pk}/practice/", "/settings/",
            "/docs/", "/docs/?q=Lesson", "/docs/new/", f"/docs/{doc.pk}/", f"/docs/{doc.pk}/settings/"]
    urls += ["/students/", f"/students/{student.pk}/"] if who == "tutor" else ["/progress/"]
    for url in urls:
        assert c.get(url).status_code == 200, url


def test_documents_visibility(tutor, student, other_student):
    doc = Document.objects.create(title="Aiko lesson", student=student, created_by=tutor)
    assert client_for(other_student).get(f"/docs/{doc.pk}/").status_code == 403
    assert "Aiko lesson" not in client_for(other_student).get("/docs/").content.decode()
    r = client_for(student).post("/docs/new/", {"title": "My notes", "lesson_date": "2026-12-09"})
    assert r.status_code == 302
    assert Document.objects.get(title="My notes").student == student


# ---------- live collaboration ----------
async def _connect(user, doc_id):
    from config.asgi import application
    from channels.db import database_sync_to_async
    from django.contrib.auth import BACKEND_SESSION_KEY, HASH_SESSION_KEY, SESSION_KEY
    from django.contrib.sessions.backends.db import SessionStore

    def make_session():
        s = SessionStore()
        s[SESSION_KEY] = str(user.pk)
        s[BACKEND_SESSION_KEY] = "django.contrib.auth.backends.ModelBackend"
        s[HASH_SESSION_KEY] = user.get_session_auth_hash()
        s.save()
        return s.session_key

    key = await database_sync_to_async(make_session)()
    comm = WebsocketCommunicator(
        application, f"/ws/docs/{doc_id}",
        headers=[(b"cookie", f"sessionid={key}".encode()), (b"origin", b"http://localhost"), (b"host", b"localhost")],
    )
    connected, code = await comm.connect()
    return comm, connected, code


@pytest.mark.asyncio
async def test_live_sync_and_persistence(tutor, student, other_student):
    from channels.db import database_sync_to_async
    import documents.consumers as consumers

    consumers.SAVE_DEBOUNCE_SECONDS = 0.05
    doc = await database_sync_to_async(Document.objects.create)(title="Live", student=student, created_by=tutor)

    # Outsiders are rejected.
    comm, ok, _ = await _connect(other_student, doc.pk)
    assert not ok

    a, ok_a, _ = await _connect(tutor, doc.pk)
    b, ok_b, _ = await _connect(student, doc.pk)
    assert ok_a and ok_b
    await a.receive_from()  # server sync step 1
    await b.receive_from()

    # Tutor types; the student receives the update.
    local = Doc()
    text = local.get("t", type=Text)
    updates = []
    local.observe(lambda e: updates.append(e.update))
    text += "こんにちは"
    await a.send_to(bytes_data=create_update_message(updates[-1]))
    received = await b.receive_from(timeout=2)
    mirror = Doc()
    handle_sync_message(received[1:], mirror)
    assert str(mirror.get("t", type=Text)) == "こんにちは"

    await a.disconnect()
    await b.disconnect()
    await asyncio.sleep(0.2)

    saved = await database_sync_to_async(lambda: bytes(Document.objects.get(pk=doc.pk).yjs_state))()
    restored = Doc()
    restored.apply_update(saved)
    assert str(restored.get("t", type=Text)) == "こんにちは"

    # A new visitor gets the saved content from the server's initial sync.
    c, ok_c, _ = await _connect(student, doc.pk)
    step1 = await c.receive_from()
    fresh = Doc()
    await c.send_to(bytes_data=create_sync_message(fresh))
    reply = await c.receive_from(timeout=2)
    handle_sync_message(reply[1:], fresh)
    assert str(fresh.get("t", type=Text)) == "こんにちは"
    await c.disconnect()


def test_ydoc_to_text():
    from pycrdt import XmlElement, XmlFragment, XmlText

    d = Doc()
    frag = d.get("default", type=XmlFragment)
    p = frag.children.append(XmlElement("paragraph"))
    p.children.append(XmlText("食べる = to eat"))
    h = frag.children.append(XmlElement("heading"))
    h.children.append(XmlText("Homework & review"))
    assert ydoc_to_text(d) == "食べる = to eat\nHomework & review"


# ---------- names ----------
def test_students_cannot_change_their_name(student):
    c = client_for(student)
    assert 'name="display_name"' not in c.get("/settings/").content.decode()
    c.post("/settings/", {"display_name": "Someone else", "email": "aiko@example.com", "current_password": "pw-12345-x",
                          "new_cards_per_day": 12})
    student.refresh_from_db()
    assert student.display_name == "Aiko" and student.new_cards_per_day == 12


def test_the_tutor_cant_rename_students(tutor, student):
    c = client_for(tutor)
    assert 'name="display_name"' not in c.get("/students/").content.decode()
    assert 'name="display_name"' not in c.get(f"/students/{student.pk}/").content.decode()


def test_the_study_page_leaves_show_reading_to_the_learner(student):
    page = client_for(student).get("/study/?mode=new").content.decode()
    assert '<input type="checkbox" id="auto-reading">' in page
