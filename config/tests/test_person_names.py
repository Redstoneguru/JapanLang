"""Names on the public forms can't carry links or addresses (config/person_names.py)."""

import pytest
from django.core.exceptions import ValidationError

from accounts.forms import LearnerSignupForm
from config.person_names import no_web_addresses
from leads.forms import GuideRequestForm
from scheduling.forms import TrialBookingForm


@pytest.mark.parametrize("name", ["Mia", "Mia Tanaka", "Jean-Luc O'Neil", "J.R. Smith", "田中 ゆき", "Dr. Ann"])
def test_real_names_pass(name):
    no_web_addresses(name)


@pytest.mark.parametrize("name", ["win-prizes.example", "visit www.spam", "http://x", "me@mail.com", "go to evil.com now"])
def test_links_and_addresses_are_refused(name):
    with pytest.raises(ValidationError):
        no_web_addresses(name)


@pytest.mark.django_db
@pytest.mark.parametrize("form, field", [(LearnerSignupForm, "first_name"), (GuideRequestForm, "first_name"),
                                         (TrialBookingForm, "name")])
def test_every_public_form_uses_it(form, field):
    assert no_web_addresses in form.base_fields[field].validators
