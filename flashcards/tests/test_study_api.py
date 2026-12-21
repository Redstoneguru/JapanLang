"""The study API: starting a session, answering, ending it, and card notes. Bad input is a
400 (never a server error), and nobody can study or note cards they can't see."""

import pytest
from django.test import Client
from rest_framework.test import APIClient

from flashcards.models import CardState, Deck, Review, StudySession

from .helpers import FORGOT, GOT_IT, LEARNING, api_for, clock, learn, local, make_deck, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture
def mia():
    return make_user("mia")


@pytest.fixture
def deck(mia):
    return make_deck("A", 5, enroll=mia)


def start(client, **body):
    return client.post("/api/study/", body, format="json")


def answer(client, card, session=None, rating=GOT_IT, **extra):
    return client.post("/api/reviews/", {"card": card, "session": session, "rating": rating, **extra}, format="json")


# ---------- starting a session ----------
@pytest.mark.parametrize("body", [
    {"mode": "practice", "deck": "abc"}, {"mode": "practice", "deck": {"id": 1}}, {"mode": ["new"]},
    {"mode": {"x": 1}}, {"time_zone": ["Asia/Tokyo"]},
])
def test_malformed_start_is_a_400(mia, deck, body):
    assert start(api_for(mia), **body).status_code == 400
    assert not StudySession.objects.exists()


def test_a_list_instead_of_an_object_is_a_400(mia, deck):
    assert api_for(mia).post("/api/study/", [1, 2], format="json").status_code == 400


def test_unknown_mode_names_itself(mia, deck):
    response = start(api_for(mia), mode="cram")
    assert response.status_code == 400 and response.json()["detail"] == "Unknown study mode 'cram'."


def test_mode_defaults_to_review(mia, deck):
    assert start(api_for(mia)).json()["mode"] == "review"


def test_start_returns_the_cards_with_what_the_page_needs(mia, deck):
    data = start(api_for(mia), mode="new").json()
    card = data["cards"][0]
    assert set(card) == {"id", "front", "reading", "back", "notes", "my_note", "is_new", "deck_title", "progress"}
    assert card["deck_title"] == "A" and card["is_new"] and data["session"]


def test_practice_on_someone_elses_private_deck_is_a_404(mia):
    private = make_deck("Secret", 2, owner=make_user("ben"))
    assert start(api_for(mia), mode="practice", deck=private.pk).status_code == 404
    assert start(api_for(mia), mode="practice", deck=10**30).status_code == 404


def test_the_browsers_zone_is_remembered(mia, deck):
    start(api_for(mia), mode="new", time_zone="Asia/Tokyo")
    mia.refresh_from_db()
    assert mia.time_zone == "Asia/Tokyo"


def test_a_made_up_zone_is_ignored(mia, deck):
    mia.time_zone = "Europe/Paris"
    mia.save()
    start(api_for(mia), mode="new", time_zone="Mars/Base")
    mia.refresh_from_db()
    assert mia.time_zone == "Europe/Paris"


def test_the_tutors_browser_zone_isnt_saved_while_viewing_as_a_student(mia, deck):
    tutor = make_user("sensei", role="tutor")
    client = Client()
    client.force_login(tutor)
    client.post(f"/students/{mia.pk}/impersonate/")
    client.post("/api/study/", {"mode": "new", "time_zone": "Asia/Tokyo"}, content_type="application/json")
    mia.refresh_from_db()
    assert mia.time_zone == "" and StudySession.objects.filter(student=mia).exists()


# ---------- answering ----------
@pytest.mark.parametrize("extra", [
    {"rating": 0}, {"rating": 5}, {"rating": "good"}, {"rating": None}, {"response_ms": -1},
    {"response_ms": 3_600_001}, {"response_ms": "fast"}, {"reading_shown": "maybe"}, {"card": "x"},
])
def test_malformed_answers_are_a_400_and_save_nothing(mia, deck, extra):
    body = {"card": deck.cards.first().pk, "rating": GOT_IT, **extra}
    assert api_for(mia).post("/api/reviews/", body, format="json").status_code == 400
    assert not Review.objects.exists() and not CardState.objects.exists()


def test_a_list_body_is_a_400(mia, deck):
    assert api_for(mia).post("/api/reviews/", ["x"], format="json").status_code == 400


def test_ratings_may_come_as_text(mia, deck):
    assert answer(api_for(mia), deck.cards.first().pk, rating="3").status_code == 201
    assert Review.objects.get().rating == 3


def test_answering_a_missing_card_is_a_404(mia, deck):
    assert answer(api_for(mia), 999999).status_code == 404
    assert answer(api_for(mia), 10**30).status_code == 404


def test_answering_a_card_in_someone_elses_private_deck_is_refused(mia):
    private = make_deck("Secret", 1, owner=make_user("ben"))
    assert answer(api_for(mia), private.cards.get().pk).status_code == 403
    assert not Review.objects.exists()


def test_someone_elses_session_isnt_used(mia, deck):
    ben = make_user("ben")
    theirs = StudySession.objects.create(student=ben, mode=StudySession.Mode.PRACTICE, deck=deck)
    response = answer(api_for(mia), deck.cards.first().pk, theirs.pk)
    review = Review.objects.get()
    assert response.json()["requeue"] is False and review.session is None and not review.is_practice


def test_a_huge_session_id_is_just_no_session(mia, deck):
    assert answer(api_for(mia), deck.cards.first().pk, 10**30).status_code == 201
    assert Review.objects.get().session is None


def test_the_reply_says_if_it_was_right_and_the_gap(mia, deck):
    data = answer(api_for(mia), deck.cards.first().pk, rating=FORGOT).json()
    assert data["correct"] is False and data["interval_days"] * 86400 == pytest.approx(60, abs=1)
    assert Review.objects.get(pk=data["id"]).rating == FORGOT


def test_answers_in_a_practice_session_dont_move_the_schedule(mia, deck):
    card = deck.cards.first()
    learn(mia, card)
    before = CardState.objects.get(card=card).due_at
    session = StudySession.objects.create(student=mia, mode=StudySession.Mode.PRACTICE, deck=deck)
    answer(api_for(mia), card.pk, session.pk, FORGOT)
    assert CardState.objects.get(card=card).due_at == before and Review.objects.filter(is_practice=True).count() == 1


# ---------- does the card come back this session? ----------
def new_answers(client, card, ratings):
    session = start(client, mode="new").json()["session"]
    return [answer(client, card, session, r).json()["requeue"] for r in ratings]


def test_a_new_card_comes_back_until_learned(mia, deck):
    assert new_answers(api_for(mia), deck.cards.first().pk, [GOT_IT, FORGOT, GOT_IT, GOT_IT]) == [True, True, True, False]


@pytest.mark.parametrize("time", ["03:40", "03:50", "03:59"])
def test_a_card_learned_just_before_4am_is_done(mia, deck, time):
    mia.time_zone = "America/Los_Angeles"
    mia.save()
    card = deck.cards.first()
    with clock(local(f"2027-01-05 {time}")):
        assert new_answers(api_for(mia), card.pk, [GOT_IT, GOT_IT]) == [True, False]
    assert CardState.objects.get(card=card).fsrs_state != LEARNING


def review_answers(student, card, ratings):
    session = start(api_for(student), mode="review").json()["session"]
    return [answer(api_for(student), card.pk, session, r).json()["requeue"] for r in ratings]


def test_a_forgotten_review_card_comes_back_until_got_right(mia, deck):
    card = deck.cards.first()
    learn(mia, card)
    assert review_answers(mia, card, [FORGOT, FORGOT, GOT_IT]) == [True, True, False]
    assert CardState.objects.get(card=card).fsrs_state == CardState.FSRSState.REVIEW


def test_a_remembered_review_card_is_done(mia, deck):
    card = deck.cards.first()
    learn(mia, card)
    assert review_answers(mia, card, [GOT_IT]) == [False]


def test_hard_counts_as_right_in_review(mia, deck):
    card = deck.cards.first()
    learn(mia, card)
    assert review_answers(mia, card, [FORGOT, 2]) == [True, False]


def test_practice_sends_back_only_forgotten_cards(mia, deck):
    card = deck.cards.first()
    learn(mia, card)
    session = StudySession.objects.create(student=mia, mode=StudySession.Mode.PRACTICE, deck=deck).pk
    client = api_for(mia)
    assert [answer(client, card.pk, session, r).json()["requeue"] for r in (FORGOT, GOT_IT)] == [True, False]


# ---------- ending a session ----------
def end(client, session, body=None):
    return client.post(f"/api/sessions/{session}/end/", body if body is not None else {}, format="json")


def test_ending_twice_keeps_the_first_end_time(mia, deck):
    session = StudySession.objects.create(student=mia, mode="new")
    end(api_for(mia), session.pk)
    first = StudySession.objects.get().ended_at
    assert end(api_for(mia), session.pk).json()["ok"] and StudySession.objects.get().ended_at == first


def test_someone_elses_session_cant_be_ended(mia):
    session = StudySession.objects.create(student=make_user("ben"), mode="new")
    assert end(api_for(mia), session.pk).status_code == 404
    assert end(api_for(mia), 10**30).status_code == 404
    assert StudySession.objects.get().ended_at is None


def test_a_finished_session_sends_the_streak_for_the_results(mia, deck):
    client = api_for(mia)
    session = start(client, mode="new").json()["session"]
    answer(client, deck.cards.first().pk, session)
    assert end(client, session, {"finished": True}).json()["streak"] == 1


def test_a_session_left_half_way_sends_no_streak(mia, deck):
    session = StudySession.objects.create(student=mia, mode="new")
    assert "streak" not in end(api_for(mia), session.pk).json()


@pytest.mark.parametrize("body", [[1], {"finished": "maybe"}])
def test_malformed_end_is_a_400(mia, body):
    session = StudySession.objects.create(student=mia, mode="new")
    assert end(api_for(mia), session.pk, body).status_code == 400


def test_leaving_the_page_ends_with_no_body(mia):
    """The page's 'pagehide' beacon posts nothing at all."""
    session = StudySession.objects.create(student=mia, mode="new")
    response = api_for(mia).post(f"/api/sessions/{session.pk}/end/")
    assert response.status_code == 200 and response.json()["nudge"] is None


def test_only_a_finished_session_can_bring_a_nudge(mia):
    session = StudySession.objects.create(student=mia, mode="new")
    assert end(api_for(mia), session.pk, {"finished": False}).json()["nudge"] is None


# ---------- card notes ----------
def note(client, card_id, text):
    return client.put(f"/api/cards/{card_id}/note/", {"text": text}, format="json")


def test_notes_on_removed_cards_are_refused(mia, deck):
    card = deck.cards.first()
    card.is_active = False
    card.save()
    assert note(api_for(mia), card.pk, "hi").status_code == 404


@pytest.mark.parametrize("body", [["x"], {"text": None}, {}, {"text": ["x"]}])
def test_malformed_notes_are_a_400(mia, deck, body):
    assert api_for(mia).put(f"/api/cards/{deck.cards.first().pk}/note/", body, format="json").status_code == 400


def test_the_tutor_can_note_any_card(mia):
    private = make_deck("Mine", 1, owner=mia)
    tutor = make_user("sensei", role="tutor")
    assert note(api_for(tutor), private.cards.get().pk, "check this").json() == {"text": "check this"}


# ---------- everyone must be logged in; the page's CSRF token is checked ----------
@pytest.mark.parametrize("method, url", [
    ("post", "/api/study/"), ("get", "/api/study/summary/"), ("post", "/api/reviews/"),
    ("put", "/api/cards/1/note/"), ("post", "/api/sessions/1/end/"), ("get", "/api/decks/"),
    ("post", "/api/decks/"), ("get", "/api/decks/1/cards/"), ("put", "/api/decks/1/cards/"),
])
def test_logged_out_is_refused(method, url):
    assert getattr(APIClient(), method)(url, {}, format="json").status_code in (401, 403)


def test_a_post_without_the_csrf_token_is_refused(mia, deck):
    client = Client(enforce_csrf_checks=True)
    client.force_login(mia)
    response = client.post("/api/reviews/", {"card": deck.cards.first().pk, "rating": 3}, content_type="application/json")
    assert response.status_code == 403 and not Review.objects.exists()


def test_summary_endpoint_matches_the_home_counts(mia, deck):
    data = api_for(mia).get("/api/study/summary/").json()
    assert (data["new"], data["due"], data["deck_count"]) == (5, 0, 1)
    assert Deck.objects.count() == 1
