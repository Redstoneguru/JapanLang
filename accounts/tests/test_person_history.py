"""The tutor sees the whole person (accounts/person_history.py): a learner's trials, booking
answers and guides on their page; a prospect's flashcards and guides on theirs."""

from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from accounts.person_history import AccountHistory, ProspectExtras, guide_requests, guide_title
from flashcards.models import Review
from leads.guides import GUIDES
from leads.models import Lead
from scheduling.models import Lesson, Prospect

from .conftest import client_for

pytestmark = pytest.mark.django_db
GUIDE = GUIDES[0]


def learner(email="mia@gmail.com") -> User:
    user = User.objects.create_user("mia", email=email, password="pw", role=User.Role.LEARNER, display_name="Mia")
    user.confirm_email()
    return user


def trial(email="mia@gmail.com", status=Lesson.Status.SCHEDULED, **prospect) -> Lesson:
    p = Prospect.objects.create(name="Mia", email=email, level=prospect.pop("level", "kana"), **prospect)
    start = timezone.now() - timedelta(days=1)
    return Lesson.objects.create(start=start, end=start + timedelta(minutes=15), kind=Lesson.Kind.TRIAL,
                                 status=status, prospect=p)


def lead(email="mia@gmail.com", guide=GUIDE.slug, confirmed=True) -> Lead:
    row = Lead.objects.create(email=email, first_name="Mia", guide=guide)
    if confirmed:
        row.confirm()
    return row


# ---------- the pieces ----------
def test_a_guide_title_comes_from_its_slug_or_falls_back_to_the_slug():
    assert guide_title(GUIDE.slug) == GUIDE.title
    assert guide_title("gone") == "gone"


def test_guide_requests_leave_out_the_flashcard_sign_up():
    lead(guide=Lead.APP_SIGNUP)
    lead(confirmed=False)
    [request] = guide_requests(Lead.objects.all())
    assert request.title == GUIDE.title and not request.confirmed


def test_account_history_shows_confirmed_trials_only():
    user = learner()
    kept, _ = trial(), trial("mia+2@gmail.com", status=Lesson.Status.PENDING)
    assert list(AccountHistory(user).trials()) == [kept]


def test_account_history_answers_come_from_a_confirmed_booking():
    user = learner()
    booked = trial(goals="Talk to my grandmother").prospect
    trial("m.ia@gmail.com", status=Lesson.Status.PENDING, goals="spam")
    assert AccountHistory(user).answers() == booked


def test_prospect_extras_without_an_account_have_no_flashcards():
    prospect = trial("ben@example.com").prospect
    assert ProspectExtras(prospect, None).flashcards() is None


def test_prospect_extras_count_the_accounts_learning(hiragana):
    user = learner()
    card = hiragana.cards.first()
    Review.objects.create(student=user, card=card, deck=hiragana, rating=Review.Rating.GOOD)
    cards = ProspectExtras(trial().prospect, user).flashcards()
    assert cards["reviews_7d"] == 1 and cards["last_studied"] is not None and cards["learned"] == 0


def test_prospect_extras_include_guides_under_the_accounts_old_address():
    user = learner("new@example.com")
    old = lead("old@example.com")
    Lead.objects.filter(pk=old.pk).update(account=user)
    prospect = trial("other@example.com").prospect
    assert [g.title for g in ProspectExtras(prospect, user).guides()] == [GUIDE.title]


# ---------- the pages ----------
def test_a_learners_page_shows_their_trial_answers_and_guides(tutor):
    user = learner()
    trial(goals="Talk to my grandmother")
    lead()
    page = client_for(tutor).get(reverse("student_detail", args=[user.pk])).content.decode()
    assert "Free trial &amp; guides" in page
    assert "Talk to my grandmother" in page and GUIDE.title in page


def test_a_learner_with_no_history_has_no_history_panel(tutor):
    user = learner()
    page = client_for(tutor).get(reverse("student_detail", args=[user.pk])).content.decode()
    assert 'id="history"' not in page


def test_a_prospects_page_shows_their_flashcards_and_guides(tutor):
    learner()
    prospect = trial().prospect
    lead()
    page = client_for(tutor).get(reverse("prospect_detail", args=[prospect.pk])).content.decode()
    assert "cards learned" in page and "hasn't studied yet" in page and GUIDE.title in page


def test_a_prospect_without_account_or_guides_has_no_extras_panel(tutor):
    prospect = trial("ben@example.com").prospect
    page = client_for(tutor).get(reverse("prospect_detail", args=[prospect.pk])).content.decode()
    assert 'id="extras"' not in page
