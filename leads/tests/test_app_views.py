"""The nudges on learners' pages and after a study session, closing the home bar, and
the tutor's funnel page."""

from datetime import timedelta

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from accounts.models import User
from flashcards.models import StudySession
from leads.models import NudgeState

from .conftest import make_trial

pytestmark = pytest.mark.django_db
HOME_BAR = "Want to say these words out loud?"


def client_for(user):
    c = Client()
    c.force_login(user)
    return c


def end_session(client, user, finished=True):
    session = StudySession.objects.create(student=user)
    url = reverse("api_session_end", args=[session.pk])
    return client.post(url, {"finished": True} if finished else {}, content_type="application/json").json()


def test_learners_home_shows_the_bar_with_a_close_button(returning_learner):
    page = client_for(returning_learner).get("/").content.decode()
    assert HOME_BAR in page and reverse("close_nudge_bar") in page and "utm_campaign=home" in page


def test_closing_the_bar_hides_it(returning_learner):
    c = client_for(returning_learner)
    assert HOME_BAR in c.get("/").content.decode()
    assert c.post(reverse("close_nudge_bar")).url == reverse("home")
    assert HOME_BAR not in c.get("/").content.decode()


def test_a_new_learners_home_has_no_bar_but_keeps_the_menu_link(learner, hiragana):
    page = client_for(learner).get("/").content.decode()
    assert HOME_BAR not in page and "Free trial lesson" in page


def test_a_finished_session_returns_a_nudge(learner):
    data = end_session(client_for(learner), learner)
    assert data["ok"] and data["nudge"]["kind"] == "session-end" and "utm_source=app" in data["nudge"]["url"]


def test_leaving_a_session_half_way_doesnt_use_up_the_days_nudge(learner):
    assert end_session(client_for(learner), learner, finished=False)["nudge"] is None
    assert NudgeState.for_user(learner).shown_on is None


def test_students_get_no_nudge(learner):
    kai = User.objects.create_user("kai", email="kai@example.com", password="pw", role=User.Role.STUDENT)
    assert end_session(client_for(kai), kai)["nudge"] is None


def test_the_progress_page_nudges_learners(learner):
    page = client_for(learner).get(reverse("my_progress")).content.decode()
    assert "A tutor can get you speaking" in page and "utm_campaign=progress" in page


def test_after_a_trial_home_has_the_quiet_link(learner, tutor, hiragana):
    make_trial(learner.email, timezone.now() - timedelta(days=1))
    page = client_for(learner).get("/").content.decode()
    assert "Ready for regular lessons?" in page and HOME_BAR not in page


def test_the_funnel_page_is_for_the_tutor_only(learner, tutor):
    assert client_for(learner).get(reverse("funnel_stats")).status_code == 403
    page = client_for(tutor).get(reverse("funnel_stats") + "?days=30").content.decode()
    assert "By campaign" in page and 'value="30" selected' in page


def test_an_odd_range_falls_back_to_90_days(tutor):
    page = client_for(tutor).get(reverse("funnel_stats") + "?days=abc").content.decode()
    assert 'value="90" selected' in page
