"""The "Open Gmail"-style button on the confirm-your-email page."""

import pytest

from scheduling.webmail import inbox_for


@pytest.mark.parametrize("email, name", [
    ("mia@gmail.com", "Gmail"), ("Mia@GoogleMail.com", "Gmail"), ("mia@hotmail.com", "Outlook"),
    ("mia@outlook.com", "Outlook"), ("mia@yahoo.com", "Yahoo Mail"), ("mia@icloud.com", "iCloud Mail"),
])
def test_known_services_get_a_link(email, name):
    assert inbox_for(email)["name"] == name


@pytest.mark.parametrize("email", ["mia@example.com", "", None, "not-an-email"])
def test_other_addresses_get_none(email):
    assert inbox_for(email) is None


def test_gmail_searches_everywhere_including_spam():
    assert "in%3Aanywhere" in inbox_for("mia@gmail.com")["url"]
