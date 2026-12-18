"""The deck API (DeckViewSet): who sees and edits which decks, and the card editor's save,
which updates, adds, reorders and removes cards in one go without losing history."""

import pytest

from flashcards.models import Card, CardState, Deck, DeckEnrollment, Review

from .helpers import GOT_IT, api_for, learn, make_deck, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture
def mia():
    return make_user("mia")


@pytest.fixture
def ben():
    return make_user("ben", role="student")


@pytest.fixture
def tutor():
    return make_user("sensei", role="tutor")


def titles(response) -> set:
    return {d["title"] for d in response.json()}


def save_cards(client, deck, cards):
    return client.put(f"/api/decks/{deck.pk}/cards/", cards, format="json")


def row(card) -> dict:
    return {"id": card.pk, "front": card.front, "reading": card.reading, "back": card.back, "notes": card.notes}


# ---------- who sees what ----------
def test_students_see_the_library_and_their_own_decks(mia, ben):
    make_deck("Library", 1)
    make_deck("Mia's", 1, owner=mia)
    make_deck("Ben's", 1, owner=ben)
    assert titles(api_for(mia).get("/api/decks/")) == {"Library", "Mia's"}


def test_the_tutor_sees_every_deck(mia, tutor):
    make_deck("Library", 1)
    make_deck("Mia's", 1, owner=mia)
    assert titles(api_for(tutor).get("/api/decks/")) == {"Library", "Mia's"}


def test_deck_fields(mia):
    deck = make_deck("Mine", 3, owner=mia, enroll=mia)
    deck.cards.filter(position=0).update(is_active=False)
    data = api_for(mia).get(f"/api/decks/{deck.pk}/").json()
    assert (data["card_count"], data["can_edit"], data["enrolled"], data["is_library"]) == (2, True, True, False)
    assert data["owner_name"] == "mia"


def test_library_deck_fields_for_a_student(mia):
    data = api_for(mia).get(f"/api/decks/{make_deck('Library', 2).pk}/").json()
    assert (data["can_edit"], data["enrolled"], data["owner_name"], data["is_library"]) == (False, False, "", True)


def test_someone_elses_deck_is_a_404_for_every_action(mia, ben):
    deck = make_deck("Ben's", 1, owner=ben)
    client = api_for(mia)
    for method, url in [("get", ""), ("patch", ""), ("delete", ""), ("get", "cards/"), ("put", "cards/"),
                        ("get", "progress/"), ("post", "enroll/")]:
        assert getattr(client, method)(f"/api/decks/{deck.pk}/{url}", [] if url == "cards/" else {}, format="json").status_code == 404
    assert Deck.objects.filter(pk=deck.pk).exists() and not DeckEnrollment.objects.filter(student=mia).exists()


# ---------- making and changing decks ----------
def test_a_new_deck_is_mine_and_in_my_decks(mia):
    data = api_for(mia).post("/api/decks/", {"title": "Verbs", "category": "Vocab"}, format="json").json()
    deck = Deck.objects.get(pk=data["id"])
    assert deck.owner == mia and not deck.is_library and DeckEnrollment.objects.filter(student=mia, deck=deck, active=True).exists()


@pytest.mark.parametrize("body", [{"title": ""}, {"title": "x" * 201}, {"title": "ok", "category": "x" * 51}, {}])
def test_bad_deck_fields_are_a_400(mia, body):
    assert api_for(mia).post("/api/decks/", body, format="json").status_code == 400
    assert not Deck.objects.exists()


def test_only_the_tutor_makes_library_decks(mia, tutor):
    assert api_for(mia).post("/api/decks/", {"title": "x", "is_library": True}, format="json").status_code == 400
    assert api_for(tutor).post("/api/decks/", {"title": "x", "is_library": True}, format="json").json()["is_library"]


def test_a_student_cant_move_their_deck_into_the_library(mia):
    deck = make_deck("Mine", 1, owner=mia)
    assert api_for(mia).patch(f"/api/decks/{deck.pk}/", {"is_library": True}, format="json").status_code == 400
    deck.refresh_from_db()
    assert not deck.is_library


def test_owner_and_timestamps_cant_be_set(mia, ben):
    deck = make_deck("Mine", 1, owner=mia)
    api_for(mia).patch(f"/api/decks/{deck.pk}/", {"owner": ben.pk, "created_at": "2001-01-01T00:00:00Z"}, format="json")
    deck.refresh_from_db()
    assert deck.owner == mia and deck.created_at.year > 2001


def test_deleting_my_deck(mia):
    deck = make_deck("Mine", 2, owner=mia, enroll=mia)
    assert api_for(mia).delete(f"/api/decks/{deck.pk}/").status_code == 204
    assert not Deck.objects.exists() and not Card.objects.exists()


def test_the_tutor_can_edit_a_students_deck(mia, tutor):
    deck = make_deck("Mine", 1, owner=mia)
    assert api_for(tutor).patch(f"/api/decks/{deck.pk}/", {"title": "Checked"}, format="json").status_code == 200


# ---------- saving the card list ----------
def test_saving_updates_adds_and_reorders(mia):
    deck = make_deck("Mine", 2, owner=mia)
    first, second = deck.cards.order_by("position")
    body = [row(second) | {"back": "changed"}, {"front": "new", "back": "card"}, row(first)]
    saved = save_cards(api_for(mia), deck, body).json()
    assert [c["front"] for c in saved] == [second.front, "new", first.front]
    assert [c["position"] for c in saved] == [0, 1, 2]
    second.refresh_from_db()
    assert second.back == "changed" and deck.cards.count() == 3


def test_leaving_a_card_out_deactivates_it_and_keeps_its_history(mia):
    deck = make_deck("Mine", 2, owner=mia, enroll=mia)
    gone, kept = deck.cards.order_by("position")
    learn(mia, gone)
    save_cards(api_for(mia), deck, [row(kept)])
    gone.refresh_from_db()
    assert not gone.is_active and Review.objects.filter(card=gone).count() == 2 and CardState.objects.filter(card=gone).exists()
    assert [c["id"] for c in api_for(mia).get(f"/api/decks/{deck.pk}/cards/").json()] == [kept.pk]


def test_sending_a_removed_card_back_restores_it(mia):
    deck = make_deck("Mine", 1, owner=mia)
    card = deck.cards.get()
    learn(mia, card)  # studied, so removing it only deactivates it
    save_cards(api_for(mia), deck, [])
    save_cards(api_for(mia), deck, [row(card)])
    card.refresh_from_db()
    assert card.is_active


def test_an_empty_list_removes_every_card(mia):
    deck = make_deck("Mine", 3, owner=mia)
    assert save_cards(api_for(mia), deck, []).json() == []
    assert not deck.cards.exists()  # nobody had studied them, so nothing is kept


def test_a_card_id_from_another_deck_makes_a_new_card_instead_of_taking_it(mia, ben):
    theirs = make_deck("Ben's", 1, owner=ben).cards.get()
    deck = make_deck("Mine", 0, owner=mia)
    saved = save_cards(api_for(mia), deck, [row(theirs) | {"back": "stolen?"}]).json()
    theirs.refresh_from_db()
    assert saved[0]["id"] != theirs.pk and theirs.back == "meaning 0" and theirs.deck.owner == ben


@pytest.mark.parametrize("bad", [
    {"front": "", "back": "x"}, {"front": "x", "back": ""}, {"front": "x"}, {"front": "x" * 501, "back": "x"},
    {"front": "x", "back": "y", "reading": "z" * 501},
])
def test_a_bad_card_saves_nothing(mia, bad):
    deck = make_deck("Mine", 1, owner=mia)
    assert save_cards(api_for(mia), deck, [{"front": "ok", "back": "ok"}, bad]).status_code == 400
    assert deck.cards.count() == 1 and deck.cards.filter(is_active=True).count() == 1


@pytest.mark.parametrize("body", [{"front": "x", "back": "y"}, "cards", None])
def test_the_card_list_must_be_a_list(mia, body):
    deck = make_deck("Mine", 1, owner=mia)
    assert save_cards(api_for(mia), deck, body).status_code == 400
    assert deck.cards.filter(is_active=True).count() == 1


def test_saving_touches_the_decks_updated_time(mia):
    deck = make_deck("Mine", 1, owner=mia)
    before = deck.updated_at
    save_cards(api_for(mia), deck, [row(deck.cards.get())])
    deck.refresh_from_db()
    assert deck.updated_at > before


def test_students_cant_change_library_cards(mia):
    deck = make_deck("Library", 1)
    assert save_cards(api_for(mia), deck, []).status_code == 403
    assert deck.cards.filter(is_active=True).count() == 1


def test_the_tutor_can_change_library_cards_without_a_cap(tutor, monkeypatch):
    from flashcards import limits
    monkeypatch.setattr(limits, "MAX_CARDS_PER_DECK", 1)
    deck = make_deck("Library", 0)
    cards = [{"front": f"{n}", "back": "x"} for n in range(3)]
    assert save_cards(api_for(tutor), deck, cards).status_code == 200 and deck.cards.count() == 3


def test_unicode_and_markup_are_stored_as_typed(mia):
    deck = make_deck("Mine", 0, owner=mia)
    card = {"front": "<script>alert(1)</script>", "reading": "ｶﾀｶﾅ 😀", "back": "it's \"quoted\""}
    saved = save_cards(api_for(mia), deck, [card]).json()[0]
    assert {k: saved[k] for k in card} == card


# ---------- progress and My decks ----------
def test_progress_endpoint(mia):
    deck = make_deck("Library", 3, enroll=mia)
    learn(mia, deck.cards.first())
    data = api_for(mia).get(f"/api/decks/{deck.pk}/progress/").json()
    assert data == {"total": 3, "seen": 1, "unseen": 2, "due": 0, "learned": 1}


def test_enroll_and_unenroll(mia):
    deck = make_deck("Library", 1)
    client = api_for(mia)
    assert client.post(f"/api/decks/{deck.pk}/enroll/").json() == {"enrolled": True}
    assert client.delete(f"/api/decks/{deck.pk}/enroll/").json() == {"enrolled": False}
    assert client.delete(f"/api/decks/{deck.pk}/enroll/").json() == {"enrolled": False}  # twice is fine
    assert DeckEnrollment.objects.get().active is False


def test_editing_a_card_keeps_its_reviews(mia):
    """Answering a card then editing its text keeps the review pointing at the same card."""
    deck = make_deck("Mine", 1, owner=mia, enroll=mia)
    card = deck.cards.get()
    api_for(mia).post("/api/reviews/", {"card": card.pk, "rating": GOT_IT}, format="json")
    save_cards(api_for(mia), deck, [row(card) | {"front": "edited"}])
    assert Review.objects.get().card.front == "edited"
