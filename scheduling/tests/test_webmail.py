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


@pytest.mark.parametrize("email, scheme", [
    ("mia@gmail.com", "googlegmail://"), ("mia@hotmail.com", "ms-outlook://"),
    ("mia@yahoo.com", "ymail://"), ("mia@icloud.com", "message://"),
])
def test_iphones_get_the_app_scheme(email, scheme):
    assert inbox_for(email)["ios"] == scheme


def test_android_opens_the_gmail_app_and_falls_back_to_the_webmail():
    intent = inbox_for("mia@gmail.com")["android"]
    assert intent.startswith("intent://#Intent;") and intent.endswith(";end")
    assert "package=com.google.android.gm;" in intent
    assert "S.browser_fallback_url=https%3A%2F%2Fmail.google.com%2F" in intent


def test_icloud_has_no_android_app():
    assert inbox_for("mia@icloud.com")["android"] is None
