from datetime import timedelta
from urllib.parse import parse_qs, urlparse

import pytest
from django.utils import timezone

from accounts.models import User
from flashcards.models import CardState
from leads.models import NudgeState
from leads.nudges import AFTER_TRIAL, HOME, PROGRESS, SESSION_END, Nudges, trial_link
from scheduling.models import BookingSettings

from .conftest import make_trial, review

pytestmark = pytest.mark.django_db
NOW = timezone.now()


def nudges(user, now=NOW, record=True):
    return Nudges(user, now, record)


def test_links_are_tagged_with_the_nudge():
    query = parse_qs(urlparse(trial_link(HOME)).query)
    assert query["utm_source"] == ["app"] and query["utm_campaign"] == [HOME] and query["from"] == ["Flashcard app"]


def test_session_end_counts_todays_cards(learner, hiragana):
    for card in hiragana.cards.all():
        review(learner, card)
    nudge = nudges(learner).at_session_end()
    assert nudge.kind == SESSION_END and nudge.text.startswith("2 cards today")
    assert "15-minute" in nudge.cta and "utm_campaign=session-end" in nudge.url


def test_a_new_milestone_replaces_the_session_end_text_and_is_shown_once(learner, hiragana):
    for card in hiragana.cards.all():
        CardState.objects.create(student=learner, card=card)
    assert nudges(learner).at_session_end().kind == "milestone-default-deck-started"
    assert NudgeState.for_user(learner).milestones == ["default-deck-started"]
    tomorrow = NOW + timedelta(days=1)
    assert nudges(learner, tomorrow).at_session_end().kind == SESSION_END


def test_one_nudge_a_day(learner):
    assert nudges(learner).at_session_end() is not None
    assert nudges(learner).at_session_end() is None
    assert nudges(learner).on_progress(0.8) is None
    assert nudges(learner).on_home() is None
    assert nudges(learner, NOW + timedelta(days=1)).at_session_end() is not None


def test_the_progress_nudge_shows_again_on_reload(learner):
    assert "85%" in nudges(learner).on_progress(0.85).text
    assert nudges(learner).on_progress(0.85).kind == PROGRESS
    assert nudges(learner).at_session_end() is None


def test_progress_without_recall_yet(learner):
    assert "speaking the words" in nudges(learner).on_progress(None).text


def test_the_home_bar_shows_every_visit_without_using_up_the_day(returning_learner):
    assert nudges(returning_learner).on_home().closable
    assert nudges(returning_learner).on_home() is not None
    assert nudges(returning_learner).at_session_end() is not None


def test_a_closed_home_bar_stays_away_for_a_week(returning_learner):
    nudges(returning_learner).close_bar()
    assert nudges(returning_learner, NOW + timedelta(days=6)).on_home() is None
    assert nudges(returning_learner, NOW + timedelta(days=7, minutes=1)).on_home() is not None


def test_no_home_bar_before_the_first_card(learner, hiragana):
    User.objects.filter(pk=learner.pk).update(date_joined=NOW - timedelta(days=2))
    learner.refresh_from_db()
    assert nudges(learner).on_home() is None


def test_no_home_bar_on_the_sign_up_day_even_after_studying(learner, hiragana):
    review(learner, hiragana.cards.first())
    assert nudges(learner).on_home() is None
    assert nudges(learner, NOW + timedelta(days=1, hours=1)).on_home().kind == HOME


def test_a_new_learners_first_invitation_is_at_the_end_of_a_session(learner, hiragana):
    review(learner, hiragana.cards.first())
    assert nudges(learner).at_session_end().kind == SESSION_END


def test_after_a_trial_a_new_learner_still_gets_the_quiet_link(learner, tutor):
    make_trial(learner.email, NOW - timedelta(days=1))
    assert nudges(learner).on_home().kind == AFTER_TRIAL


def test_only_learners_get_nudges(tutor):
    assert nudges(tutor).on_home() is None and nudges(tutor).at_session_end() is None


def test_nothing_while_a_trial_is_booked(learner):
    make_trial(learner.email, NOW + timedelta(days=1))
    n = nudges(learner)
    assert n.on_home() is None and n.at_session_end() is None and n.on_progress(0.9) is None


def test_after_a_trial_only_the_quiet_regular_lessons_link(learner, tutor):
    make_trial(learner.email, NOW - timedelta(days=1))
    home = nudges(learner).on_home()
    assert home.kind == AFTER_TRIAL and home.quiet and home.url.startswith("mailto:sensei@example.com")
    assert nudges(learner).at_session_end() is None


def test_after_a_trial_with_repeat_trials_on_the_nudges_carry_on(returning_learner):
    BookingSettings.objects.update_or_create(pk=BookingSettings.load().pk, defaults={"allow_repeat_trials": True})
    make_trial(returning_learner.email, NOW - timedelta(days=1))
    assert nudges(returning_learner).on_home().kind == HOME


def test_a_full_week_says_when_the_next_free_trials_are(returning_learner):
    BookingSettings.objects.update_or_create(pk=BookingSettings.load().pk, defaults={"max_trials_per_week": 1})
    make_trial("ben@example.com", NOW + timedelta(minutes=30))
    assert "This week's free trials are taken" in nudges(returning_learner).on_home().text


def test_viewing_as_the_learner_records_nothing(learner):
    nudges(learner, record=False).at_session_end()
    nudges(learner, record=False).close_bar()
    state = NudgeState.for_user(learner)
    assert state.shown_on is None and state.bar_closed_at is None
