"""Start free: pick decks (session only), then create the account or log in."""

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from accounts.deck_choice import SESSION_KEY, DeckChoice
from flashcards.models import Deck, DeckEnrollment
from leads.models import FunnelCount

from .conftest import client_for

User = get_user_model()
pytestmark = pytest.mark.django_db
SIGNUP = {"first_name": "Mia", "email": "mia@example.com", "password": "Kana-2027!", "website": ""}
STUDY_NEW = "/study/?mode=new"


@pytest.fixture
def katakana(db):
    return Deck.objects.create(title="Katakana", is_library=True, description="For foreign words.")


@pytest.fixture
def private_deck(student):
    return Deck.objects.create(title="Kai's words", owner=student)


def pick(client, *decks):
    return client.post(reverse("deck_picker"), {"decks": [d.pk for d in decks]})


def my_decks(user) -> set[str]:
    return set(DeckEnrollment.objects.filter(student=user, active=True).values_list("deck__title", flat=True))


def count(event) -> int:
    row = FunnelCount.objects.filter(event=event).first()
    return row.count if row else 0


# ---------- step 1: the picker ----------
def test_picker_lists_library_decks_with_the_default_ticked(client, hiragana, katakana, private_deck):
    page = client.get(reverse("deck_picker")).content.decode()
    assert "Hiragana" in page and "Katakana" in page and "For foreign words." in page and "Kai's words" not in page
    assert f'value="{hiragana.pk}" checked' in page and f'value="{katakana.pk}" checked' not in page
    assert "Next you'll create a free account" in page


def test_picking_keeps_the_choice_in_the_session_only(client, hiragana, katakana):
    response = pick(client, katakana)
    assert response.url == reverse("study_preview") and client.session[SESSION_KEY] == [katakana.pk]
    assert not User.objects.exists() and not DeckEnrollment.objects.exists()
    assert count(FunnelCount.Event.PICKED_DECKS) == 1


def test_picking_nothing_asks_again(client, hiragana):
    response = client.post(reverse("deck_picker"), {})
    assert response.status_code == 200 and "Pick at least one deck" in response.content.decode()


def test_personal_decks_cant_be_picked(client, hiragana, private_deck):
    response = client.post(reverse("deck_picker"), {"decks": [private_deck.pk]})
    assert response.status_code == 200 and SESSION_KEY not in client.session


def test_coming_back_shows_the_earlier_picks(client, hiragana, katakana):
    pick(client, katakana)
    page = client.get(reverse("deck_picker")).content.decode()
    assert f'value="{katakana.pk}" checked' in page and f'value="{hiragana.pk}" checked' not in page


def test_logged_in_users_go_home(learner):
    assert client_for(learner).get(reverse("deck_picker")).url == reverse("home")


# ---------- step 2: the account ----------
def test_account_page_lists_the_picks_with_a_change_link(client, hiragana, katakana):
    pick(client, katakana)
    page = client.get(reverse("signup")).content.decode()
    assert "Your decks are ready to go" in page and "Katakana" in page and reverse("deck_picker") in page


def test_account_page_without_picks_offers_the_default_deck(client, hiragana):
    page = client.get(reverse("signup")).content.decode()
    assert "You'll start with" in page and "Hiragana" in page and "Pick your decks" in page


def test_signing_up_gives_exactly_the_picked_decks_and_starts_studying(client, hiragana, katakana, mailoutbox):
    pick(client, katakana)
    response = client.post(reverse("signup"), SIGNUP)
    user = User.objects.get(email="mia@example.com")
    assert response.url == STUDY_NEW and my_decks(user) == {"Katakana"}
    assert SESSION_KEY not in client.session and count(FunnelCount.Event.SIGNED_UP_WITH_PICKS) == 1


def test_signing_up_with_the_default_ticked_keeps_it(client, hiragana, katakana, mailoutbox):
    pick(client, hiragana, katakana)
    client.post(reverse("signup"), SIGNUP)
    assert my_decks(User.objects.get(email="mia@example.com")) == {"Hiragana", "Katakana"}


def test_signing_up_without_picks_gets_the_default_deck(client, hiragana, mailoutbox):
    client.post(reverse("signup"), SIGNUP)
    assert my_decks(User.objects.get(email="mia@example.com")) == {"Hiragana"}
    assert count(FunnelCount.Event.SIGNED_UP_WITH_PICKS) == 0


def test_leaving_without_an_account_saves_nothing(client, hiragana, katakana):
    pick(client, katakana)
    client.get(reverse("signup"))
    assert not User.objects.exists() and not DeckEnrollment.objects.exists()


# ---------- already have an account: log in and the picks are added ----------
def test_a_taken_email_offers_log_in_and_back_to_studying(client, hiragana, learner, katakana):
    pick(client, katakana)
    page = client.post(reverse("signup"), {**SIGNUP, "email": "MIA@example.com"}).content.decode()
    assert "Log in instead" in page and "next=%2Fstudy%2F%3Fmode%3Dnew" in page
    assert "Your picked decks will be added" in page


def test_logging_in_adds_the_picks_and_keeps_existing_decks(client, hiragana, learner, katakana):
    DeckEnrollment.enroll(learner, hiragana)
    pick(client, katakana)
    response = client.post(reverse("login") + "?next=" + STUDY_NEW,
                           {"username": "mia@example.com", "password": "Kana-2027!", "next": STUDY_NEW})
    assert response.url == STUDY_NEW and my_decks(learner) == {"Hiragana", "Katakana"}
    assert SESSION_KEY not in client.session and count(FunnelCount.Event.LOGGED_IN_WITH_PICKS) == 1
    messages = [str(m) for m in response.wsgi_request._messages]
    assert messages == ["Added Katakana to your decks."]


def test_a_removed_deck_comes_back_with_its_progress(client, learner, katakana):
    enrollment = DeckEnrollment.enroll(learner, katakana)
    DeckEnrollment.objects.filter(pk=enrollment.pk).update(active=False)
    pick(client, katakana)
    client.post(reverse("login"), {"username": "mia", "password": "Kana-2027!"})
    assert DeckEnrollment.objects.get(pk=enrollment.pk).active


def test_logging_in_without_picks_changes_nothing(client, hiragana, learner):
    before = my_decks(learner)
    client.post(reverse("login"), {"username": "mia", "password": "Kana-2027!"})
    assert my_decks(learner) == before and not FunnelCount.objects.exists()


# ---------- the DeckChoice class itself ----------
def test_names_in_the_message_read_naturally():
    from accounts.signals import _names
    decks = [Deck(title=t) for t in ("Katakana", "Numbers", "Phrases")]
    assert _names(decks[:1]) == "Katakana" and _names(decks) == "Katakana, Numbers and Phrases"


def test_save_ignores_unknown_and_personal_decks(rf, hiragana, private_deck):
    request = rf.get("/")
    request.session = {}
    assert DeckChoice(request).save([hiragana.pk, private_deck.pk, 99999]) == [hiragana.pk]
