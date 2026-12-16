"""The free trial form: name, email and level only; where they came from rides along unseen."""

import pytest

from scheduling.forms import TrialBookingForm

DATA = {"start": "2027-03-02T16:00:00-08:00", "name": "Mia", "email": "mia@example.com", "heard_from": "A friend"}


def test_only_name_email_and_level_are_shown():
    shown = [f.name for f in TrialBookingForm().visible_fields() if f.name != "website"]
    assert shown == ["name", "email", "level"]


def test_where_they_came_from_is_hidden():
    assert TrialBookingForm()["heard_from"].is_hidden


def test_app_learners_carry_no_source_field():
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
def test_booking_page_keeps_the_source_but_asks_no_extra_questions(client):
    page = client.get("/book/?from=Kana%20guide").content.decode()
    assert 'value="Kana guide"' in page
    for question in ("How did you hear about us", "What would you like to do", "Anything else"):
        assert question not in page
