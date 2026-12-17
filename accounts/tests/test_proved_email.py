"""The email address a browser proved by clicking a link sent to it."""

from django.test import RequestFactory

from accounts.known_visitor import first_name
from accounts.proved_email import SESSION_KEY, ProvedEmail


def proved(session=None) -> ProvedEmail:
    request = RequestFactory().get("/")
    request.session = {} if session is None else session
    return ProvedEmail(request)


def test_nothing_is_proved_at_first():
    assert not proved().proves("mia@example.com")


def test_a_remembered_address_is_proved_in_any_case_or_spacing():
    p = proved()
    p.remember(" Mia@Example.com ")
    assert p.session[SESSION_KEY] == "mia@example.com"
    assert p.proves("MIA@example.com") and not p.proves("ken@example.com")


def test_an_empty_address_is_never_proved():
    p = proved()
    p.remember("")
    assert SESSION_KEY not in p.session and not p.proves("")


def test_first_name_is_the_first_word():
    assert first_name("Mia Tanaka") == "Mia" and first_name("  Ken ") == "Ken"
    assert first_name("") == "" and first_name(None) == "" and len(first_name("x" * 90)) == 60
