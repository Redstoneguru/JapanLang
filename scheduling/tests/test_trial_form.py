"""The free trial form: learners booking from the app aren't asked how they heard about us."""

import pytest

from scheduling.forms import TrialBookingForm

DATA = {"start": "2027-03-02T16:00:00-08:00", "name": "Mia", "email": "mia@example.com", "heard_from": "A friend"}


def test_visitors_are_asked():
    assert "heard_from" in TrialBookingForm().fields


def test_app_learners_are_not_asked():
    assert "heard_from" not in TrialBookingForm(from_app=True).fields


def test_visitor_answer_is_kept():
    form = TrialBookingForm(DATA)
    assert form.is_valid(), form.errors
    assert form.prospect_details()["heard_from"] == "A friend"


def test_app_learner_is_recorded_as_from_the_app():
    form = TrialBookingForm(DATA, from_app=True)
    assert form.is_valid(), form.errors
    assert form.prospect_details()["heard_from"] == TrialBookingForm.FROM_THE_APP


@pytest.mark.django_db
def test_booking_page_hides_the_question_for_a_learner(client, django_user_model):
    learner = django_user_model.objects.create_user("mia", email="mia@example.com", password="pw", role="learner")
    assert "How did you hear about us" in client.get("/book/").content.decode()
    client.force_login(learner)
    assert "How did you hear about us" not in client.get("/book/").content.decode()
