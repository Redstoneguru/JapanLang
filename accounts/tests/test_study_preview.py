"""After picking decks: a free trial of the first cards, then a sign-up pop-up that saves them."""

import json

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from accounts.deck_choice import SESSION_KEY as PICKS
from accounts.trial_cards import SESSION_KEY as TRIAL, TRIAL_SIZE
from flashcards.models import CardState, Deck, DeckEnrollment, Review, StudySession

from .conftest import client_for

User = get_user_model()
pytestmark = pytest.mark.django_db
SIGNUP = {"first_name": "Mia", "email": "mia@example.com", "password": "Kana-2027!", "website": ""}
FORGOT, GOT_IT = 1, 3


@pytest.fixture
def katakana(db):
    deck = Deck.objects.create(title="Katakana", is_library=True)
    for n, front in enumerate("アイウエオカキ"):
        deck.cards.create(front=front, back=str(n), position=n)
    return deck


def pick(client, *decks):
    return client.post(reverse("deck_picker"), {"decks": [d.pk for d in decks]})


def trial_page(client):
    return client.get(reverse("study_preview"))


def trial_cards(response) -> list[dict]:
    """The first set: what a new tab studies (the page hands out more for "Later")."""
    return response.context["trial_cards"][:TRIAL_SIZE]


def answers_learning(card_ids, extra=()) -> str:
    """Two "Got it"s for each card (all learned), after any extra answers."""
    items = list(extra) + [{"card": c, "rating": GOT_IT, "response_ms": 2000} for c in card_ids for _ in range(2)]
    return json.dumps(items)


# ---------- the trial page ----------
def test_picking_decks_goes_to_the_trial(client, katakana):
    assert pick(client, katakana).url == reverse("study_preview")


def test_trial_page_is_the_real_study_page_with_the_first_five_cards(client, katakana):
    pick(client, katakana)
    response = trial_page(client)
    page = response.content.decode()
    assert [c["front"] for c in trial_cards(response)] == list("アイウエオ")
    assert 'id="trial-cards"' in page and 'id="card"' in page and 'data-rating="3"' in page
    assert "trial_source.js" in page and "study.js" in page and "trial-banner" not in page
    assert client.session[TRIAL] == [c["id"] for c in response.context["trial_cards"]]  # every set handed out


def test_scripts_load_in_the_order_the_trial_needs(client, katakana):
    pick(client, katakana)
    page = trial_page(client).content.decode()
    order = [page.index(s) for s in ("trial_rule.js", "trial_source.js", "window.STUDY", "trial_page.js", "retry.js", "study.js?v=")]
    assert order == sorted(order)


def test_trial_cards_come_from_the_first_picked_deck(client, hiragana, katakana):
    pick(client, hiragana, katakana)
    assert [c["front"] for c in trial_cards(trial_page(client))] == ["あ"]


def test_signup_popup_is_on_the_page_and_holds_the_answers_field(client, katakana):
    pick(client, katakana)
    page = trial_page(client).content.decode()
    assert 'data-trial-size="5" open' in page and 'name="trial_answers"' in page and "aren't saved yet" in page


def test_without_picks_the_trial_sends_them_to_the_first_question(client):
    assert trial_page(client).url == reverse("start")


def test_logged_in_users_go_home(learner):
    assert client_for(learner).get(reverse("study_preview")).url == reverse("home")


def test_decks_without_cards_still_offer_sign_up(client):
    empty = Deck.objects.create(title="Empty", is_library=True)
    pick(client, empty)
    page = trial_page(client).content.decode()
    assert "have no cards yet" in page and 'name="password"' in page and "trial_source.js" not in page


# ---------- signing up saves the trial ----------
def test_signing_up_records_the_trial_as_real_reviews_due_tomorrow(client, katakana, mailoutbox):
    pick(client, katakana)
    ids = [c["id"] for c in trial_cards(trial_page(client))]
    forgot_first = [{"card": ids[0], "rating": FORGOT, "response_ms": 4000}]
    response = client.post(reverse("study_preview"), {**SIGNUP, "trial_answers": answers_learning(ids, forgot_first)})
    user = User.objects.get(email="mia@example.com")
    assert response.url == reverse("home")
    assert Review.objects.filter(student=user).count() == 11
    states = CardState.objects.filter(student=user)
    assert states.count() == 5 and all(s.fsrs_state == CardState.FSRSState.REVIEW for s in states)
    assert all(0 < s.interval_days <= 1 for s in states)  # due the next study day
    assert StudySession.objects.get(student=user).mode == StudySession.Mode.NEW
    assert TRIAL not in client.session and PICKS not in client.session


def test_the_review_tile_says_the_progress_was_saved(client, katakana, mailoutbox):
    pick(client, katakana)
    ids = [c["id"] for c in trial_cards(trial_page(client))]
    response = client.post(reverse("study_preview"), {**SIGNUP, "trial_answers": answers_learning(ids)}, follow=True)
    page = response.content.decode()
    assert "5 cards saved, back for review tomorrow" in page and "Progress saved" not in page


def test_signing_up_before_finishing_starts_a_normal_session(client, katakana, mailoutbox):
    pick(client, katakana)
    trial_page(client)
    response = client.post(reverse("study_preview"), {**SIGNUP, "trial_answers": ""})
    user = User.objects.get(email="mia@example.com")
    assert response.url == "/study/?mode=new" and not Review.objects.filter(student=user).exists()
    assert set(DeckEnrollment.objects.filter(student=user, active=True).values_list("deck__title", flat=True)) == {"Katakana"}


def test_answers_for_cards_outside_the_trial_are_ignored(client, katakana, hiragana, mailoutbox):
    pick(client, katakana)
    trial_page(client)
    sneaky = answers_learning([hiragana.cards.get().pk])
    client.post(reverse("study_preview"), {**SIGNUP, "trial_answers": sneaky})
    assert not Review.objects.exists()


def test_mistakes_reopen_the_popup_with_the_errors(client, katakana, mailoutbox):
    pick(client, katakana)
    trial_page(client)
    response = client.post(reverse("study_preview"), {**SIGNUP, "password": "123", "trial_answers": "[]"})
    page = response.content.decode()
    assert response.status_code == 200 and "data-has-errors" in page and "errorlist" in page
    assert not User.objects.exists()


def test_a_taken_email_offers_log_in_and_records_nothing(client, learner, katakana):
    pick(client, katakana)
    ids = [c["id"] for c in trial_cards(trial_page(client))]
    page = client.post(reverse("study_preview"), {**SIGNUP, "trial_answers": answers_learning(ids)}).content.decode()
    assert "Log in instead" in page and not Review.objects.exists()


def stale_login(client):
    """A session that still names an account that's gone (deleted, or its password changed elsewhere).
    Django's login() clears such a session, which used to lose the trial and the UTM tags."""
    session = client.session
    session["_auth_user_id"] = "99999"
    session["_auth_user_backend"] = "django.contrib.auth.backends.ModelBackend"
    session["_auth_user_hash"] = "x"
    session.save()


def test_the_trial_and_utm_tags_survive_an_old_login_in_the_session(client, katakana, mailoutbox):
    from leads.models import Lead
    client.get("/?utm_source=tiktok")
    pick(client, katakana)
    ids = [c["id"] for c in trial_cards(trial_page(client))]
    stale_login(client)
    client.post(reverse("study_preview"), {**SIGNUP, "trial_answers": answers_learning(ids)})
    user = User.objects.get(email="mia@example.com")
    assert Review.objects.filter(student=user).count() == 10
    assert set(DeckEnrollment.objects.filter(student=user, active=True).values_list("deck__title", flat=True)) == {"Katakana"}
    assert Lead.objects.get().utm_source == "tiktok"


# ---------- one trial per tab ----------
def test_answers_for_an_earlier_pick_are_still_saved(client, hiragana, katakana, mailoutbox):
    """The tab kept the Katakana cards after Hiragana was picked; their answers still count."""
    pick(client, katakana)
    ids = [c["id"] for c in trial_cards(trial_page(client))]
    pick(client, hiragana)
    trial_page(client)
    client.post(reverse("study_preview"), SIGNUP | {"trial_answers": answers_learning(ids)})
    user = User.objects.get(email="mia@example.com")
    assert Review.objects.filter(student=user).count() == 10
    assert list(DeckEnrollment.objects.filter(student=user, active=True).values_list("deck__title", flat=True)) == ["Hiragana"]


def test_the_deck_name_can_be_swapped_by_the_script(client, katakana):
    pick(client, katakana)
    assert '<span id="study-label">Katakana</span>' in trial_page(client).content.decode()


def test_signing_up_still_works_when_a_trial_card_was_deleted(client, katakana, mailoutbox):
    pick(client, katakana)
    ids = [c["id"] for c in trial_cards(trial_page(client))]
    katakana.cards.filter(pk=ids[0]).delete()
    response = client.post(reverse("study_preview"), SIGNUP | {"trial_answers": answers_learning(ids)})
    user = User.objects.get(email="mia@example.com")
    assert response.status_code == 302 and Review.objects.filter(student=user).count() == 8


def test_the_sign_up_popup_shows_no_deck_information(client, katakana):
    pick(client, katakana)
    page = trial_page(client).content.decode()
    popup = page[page.index("data-signup-dialog"):]
    assert "deck-chips" not in popup and "Katakana</span>" not in popup


def test_the_finished_message_is_one_line(client, katakana):
    pick(client, katakana)
    page = trial_page(client).content.decode()
    assert '<span class="when-finished">Your <span data-trial-cards>cards</span> aren\'t saved yet</span>' in page
    assert "trial-result" not in page and "data-first-try" not in page and "data-learned" not in page


def test_the_trial_shows_readings_from_the_start(client, katakana):
    pick(client, katakana)
    assert '<input type="checkbox" id="auto-reading" checked>' in trial_page(client).content.decode()
