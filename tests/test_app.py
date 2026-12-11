import asyncio
from datetime import timedelta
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
from flashcards import services
from flashcards.models import CardNote, CardState, Deck, Review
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
    review_at(student, card, 3, t)  # Got it again -> graduates to multi-day reviews
    state.refresh_from_db()
    assert state.fsrs_state == CardState.FSRSState.REVIEW
    assert state.interval_days >= 1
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


def test_review_api_reports_requeue(student, library):
    c = client_for(student)
    card = library.cards.first()
    res = c.post("/api/reviews/", {"card": card.id, "rating": 1}, content_type="application/json").json()
    assert res["requeue"] is True  # study page brings it back this session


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
    assert study_summary(student)["new"] == 4  # 10 - 6, regardless of which deck they came from
    assert len(study(c, "new").json()["cards"]) == 4

    # Practice or re-answering a card doesn't use up the allowance; only first sightings do.
    answer(c, data["cards"][0]["id"], data["session"], 3)
    assert study_summary(student)["new"] == 4

    r = c.post("/settings/", {"new_cards_per_day": 30})
    assert r.status_code == 302
    student.refresh_from_db()
    assert student.new_cards_per_day == 30 and study_summary(student)["new"] == 24
    c.post("/settings/", {"new_cards_per_day": 0})
    assert study(c, "new").json()["cards"] == []  # 0 pauses new cards
    assert "new cards are paused" in c.get("/").content.decode()
    assert c.post("/settings/", {"new_cards_per_day": 500}).status_code == 200  # rejected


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
    assert "?mode=review" in home and "5</span>" in home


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
    # Removing a card deactivates it (keeps history) rather than deleting.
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
    c.post("/settings/", {"display_name": "Someone else", "new_cards_per_day": 12})
    student.refresh_from_db()
    assert student.display_name == "Aiko" and student.new_cards_per_day == 12


def test_new_students_have_no_name_field(tutor, student):
    c = client_for(tutor)
    assert 'name="display_name"' not in c.get("/students/").content.decode()
    assert 'name="display_name"' not in c.get(f"/students/{student.pk}/").content.decode()
    c.post("/students/", {"username": "kenji", "email": "", "display_name": "Ignored",
                          "password1": "a-Long-pass-123", "password2": "a-Long-pass-123"})
    kenji = User.objects.get(username="kenji")
    assert kenji.display_name == "" and kenji.name == "kenji"  # shown by username
