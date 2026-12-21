"""The deck and study pages (flashcards/views.py): what each person sees, who may change
what, and the New deck form."""

from html import unescape

import pytest
from django.test import Client

from flashcards.models import Card, Deck, DeckEnrollment, Review

from .helpers import learn, make_deck, make_user

pytestmark = pytest.mark.django_db


@pytest.fixture
def mia():
    return make_user("mia")


@pytest.fixture
def tutor():
    return make_user("sensei", role="tutor")


def browser(user=None) -> Client:
    client = Client()
    if user:
        client.force_login(user)
    return client


def page(client, url) -> str:
    return " ".join(unescape(client.get(url).content.decode()).split())


# ---------- everything needs a login ----------
@pytest.mark.parametrize("url", ["/decks/", "/decks/new/", "/decks/1/", "/decks/1/edit/", "/study/", "/decks/1/practice/"])
def test_pages_send_visitors_to_log_in(url):
    response = browser().get(url)
    assert response.status_code == 302 and "/login" in response["Location"]


@pytest.mark.parametrize("url", ["/decks/1/delete/", "/decks/1/add/", "/decks/1/remove/"])
def test_actions_send_visitors_to_log_in(url):
    assert browser().post(url).status_code == 302 and not DeckEnrollment.objects.exists()


# ---------- the deck list ----------
def test_deck_list_splits_my_decks_from_ones_to_add(mia):
    make_deck("Studying", 1, enroll=mia)
    make_deck("Library", 1)
    make_deck("Ben's", 1, owner=make_user("ben", role="student"))
    response = browser(mia).get("/decks/")
    assert [i["deck"].title for i in response.context["mine"]] == ["Studying"]
    assert [i["deck"].title for i in response.context["available"]] == ["Library"]
    assert response.context["students"] == []


def test_a_removed_deck_offers_add_back(mia):
    deck = make_deck("Library", 2, enroll=mia)
    learn(mia, deck.cards.first())
    DeckEnrollment.objects.update(active=False)
    assert "+ Add back" in page(browser(mia), "/decks/")


def test_my_own_decks_say_so(mia):
    make_deck("Mine", 1, owner=mia, enroll=mia)
    assert "Made by you" in page(browser(mia), "/decks/")


def test_deck_titles_are_escaped(mia):
    make_deck("<script>x()</script>", 1, owner=mia, enroll=mia)
    raw = browser(mia).get("/decks/").content.decode()
    assert "<script>x()</script>" not in raw and "&lt;script&gt;" in raw


# ---------- a deck's page ----------
def test_someone_elses_deck_is_a_404(mia):
    deck = make_deck("Ben's", 1, owner=make_user("ben"))
    for url in ("", "edit/", "practice/"):
        assert browser(mia).get(f"/decks/{deck.pk}/{url}").status_code == 404
    assert browser(mia).post(f"/decks/{deck.pk}/add/").status_code == 404


def test_deck_page_lists_only_active_cards(mia):
    deck = make_deck("Library", 3, enroll=mia)
    deck.cards.filter(position=0).update(is_active=False)
    assert len(browser(mia).get(f"/decks/{deck.pk}/").context["cards"]) == 2


def test_practice_button_states(mia):
    deck = make_deck("Library", 2, enroll=mia)
    assert "No learned cards in this deck yet" in page(browser(mia), f"/decks/{deck.pk}/")
    learn(mia, deck.cards.first())
    assert "Extra practice (1 learned)" in page(browser(mia), f"/decks/{deck.pk}/")


def test_a_deck_not_in_my_decks_offers_to_add_it(mia):
    deck = make_deck("Library", 2)
    text = page(browser(mia), f"/decks/{deck.pk}/")
    assert "+ Add to My decks" in text and "Remove from My decks" not in text and "/practice/" not in text


def test_the_practice_page_opens_for_any_visible_deck(mia):
    deck = make_deck("Library", 1)
    response = browser(mia).get(f"/decks/{deck.pk}/practice/")
    assert response.status_code == 200 and response.context["mode"] == "practice"


# ---------- the study page ----------
@pytest.mark.parametrize("asked, mode", [("new", "new"), ("review", "review"), ("practice", "review"), ("", "review"), ("x", "review")])
def test_the_study_page_only_offers_new_or_review(mia, asked, mode):
    response = browser(mia).get(f"/study/?mode={asked}")
    assert response.context["mode"] == mode and f'mode: "{mode}"' in response.content.decode()


def test_the_study_page_title_says_the_mode(mia):
    assert "<title>New cards" in browser(mia).get("/study/?mode=new").content.decode()


def test_the_study_page_marks_keyboard_hints_so_phones_can_hide_them(mia):
    """static/css/app.css hides .shortcut and .hint-keys on touch screens and shows .hint-touch."""
    html = browser(mia).get("/study/?mode=review").content.decode()
    assert html.count('<small class="shortcut">') == 2
    assert '<span class="hint-keys">Click or press' in html and '<span class="hint-touch">Tap to flip</span>' in html


def test_the_study_page_can_be_swiped_with_the_deck_line_above_the_card(mia):
    """card_swipe.js tints #swipe-tint; on phones the deck line moves with the centred card."""
    html = browser(mia).get("/study/?mode=review").content.decode()
    assert 'id="swipe-tint"' in html and "js/card_swipe.js" in html
    stage = html[html.index('class="study-stage"'):html.index('id="ratings"')]
    assert 'class="row faint study-meta"' in stage and 'id="card"' in stage


# ---------- making a deck ----------
def test_making_a_deck(mia):
    response = browser(mia).post("/decks/new/", {"title": " Verbs ", "category": "Vocab", "description": " ok "})
    deck = Deck.objects.get()
    assert response["Location"] == f"/decks/{deck.pk}/edit/"
    assert (deck.title, deck.category, deck.description, deck.owner, deck.is_library) == ("Verbs", "Vocab", "ok", mia, False)
    assert DeckEnrollment.objects.filter(student=mia, deck=deck, active=True).exists()


def test_a_blank_title_becomes_untitled(mia):
    browser(mia).post("/decks/new/", {"title": "   "})
    assert Deck.objects.get().title == "Untitled deck"


@pytest.mark.parametrize("field, length", [("title", 201), ("category", 51)])
def test_too_long_is_shown_on_the_form_not_saved(mia, field, length):
    response = browser(mia).post("/decks/new/", {"title": "ok", field: "x" * length})
    assert response.status_code == 200 and not Deck.objects.exists()
    assert "errorlist" in response.content.decode() and "x" * length in response.content.decode()


def test_only_the_tutor_can_add_to_the_library(mia, tutor):
    browser(mia).post("/decks/new/", {"title": "Mine", "is_library": "on"})
    browser(tutor).post("/decks/new/", {"title": "Theirs", "is_library": "on"})
    assert not Deck.objects.get(title="Mine").is_library and Deck.objects.get(title="Theirs").is_library


def test_the_form_has_length_limits(mia):
    html = browser(mia).get("/decks/new/").content.decode()
    assert 'name="title" required autofocus maxlength="200"' in html and 'name="category" maxlength="50"' in html


# ---------- editing and deleting ----------
def test_students_cant_open_the_editor_for_library_decks(mia):
    assert browser(mia).get(f"/decks/{make_deck('Library', 1).pk}/edit/").status_code == 403


def test_the_editor_limits_card_lengths(mia):
    deck = make_deck("Mine", 1, owner=mia)
    html = browser(mia).get(f"/decks/{deck.pk}/edit/").content.decode()
    assert html.count('maxlength="500"') == 3 and 'id="deck-title" maxlength="200"' in html


def test_deleting_a_studied_deck_hides_it_but_keeps_its_history(mia):
    deck = make_deck("Mine", 1, owner=mia, enroll=mia)
    learn(mia, deck.cards.get())
    assert browser(mia).post(f"/decks/{deck.pk}/delete/")["Location"] == "/decks/"
    assert not Deck.objects.exists() and Deck.all_objects.get().deleted_at is not None
    assert Review.objects.filter(deck=deck).exists() and Card.objects.filter(deck=deck).exists()
    assert browser(mia).get(f"/decks/{deck.pk}/").status_code == 404
    assert not DeckEnrollment.objects.filter(deck=deck, active=True).exists()


def test_deleting_a_deck_nobody_studied_removes_it(mia):
    deck = make_deck("Mine", 2, owner=mia, enroll=mia)
    browser(mia).post(f"/decks/{deck.pk}/delete/")
    assert not Deck.all_objects.exists() and not Card.objects.exists()


def test_delete_needs_a_post_and_the_right_person(mia):
    library = make_deck("Library", 1)
    assert browser(mia).get(f"/decks/{library.pk}/delete/").status_code == 405
    assert browser(mia).post(f"/decks/{library.pk}/delete/").status_code == 403
    assert Deck.objects.filter(pk=library.pk).exists()


# ---------- adding and removing decks ----------
def test_add_and_remove_go_back_to_a_safe_next_page(mia):
    deck = make_deck("Library", 1)
    assert browser(mia).post(f"/decks/{deck.pk}/add/", {"next": "/decks/"})["Location"] == "/decks/"
    assert browser(mia).post(f"/decks/{deck.pk}/remove/", {"next": "/"})["Location"] == "/"


@pytest.mark.parametrize("next_url", ["https://evil.example/", "//evil.example/", "javascript:alert(1)"])
def test_add_and_remove_ignore_an_outside_next_page(mia, next_url):
    deck = make_deck("Library", 1)
    assert browser(mia).post(f"/decks/{deck.pk}/add/", {"next": next_url})["Location"] == f"/decks/{deck.pk}/"
    assert browser(mia).post(f"/decks/{deck.pk}/remove/", {"next": next_url})["Location"] == "/decks/"


def test_add_and_remove_need_a_post(mia):
    deck = make_deck("Library", 1)
    assert browser(mia).get(f"/decks/{deck.pk}/add/").status_code == 405
    assert not DeckEnrollment.objects.exists()


def test_adding_back_keeps_progress_and_moves_the_deck_to_the_end_of_the_rotation(mia):
    deck = make_deck("Library", 2, enroll=mia)
    make_deck("Other", 1, enroll=mia)
    learn(mia, deck.cards.first())
    client = browser(mia)
    client.post(f"/decks/{deck.pk}/remove/")
    client.post(f"/decks/{deck.pk}/add/")
    enrollment = DeckEnrollment.objects.get(deck=deck)
    assert enrollment.active and enrollment.added_at > DeckEnrollment.objects.get(deck__title="Other").added_at
    assert Review.objects.filter(student=mia).count() == 2
