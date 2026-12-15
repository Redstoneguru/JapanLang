"""One person behind different spellings of an email, for the one-free-trial rule."""

import pytest

from scheduling.email_keys import email_key, same_person_emails


@pytest.mark.parametrize("email, key", [
    ("Mia@Example.com", "mia@example.com"), ("mia+trial2@example.com", "mia@example.com"),
    ("m.i.a@gmail.com", "mia@gmail.com"), ("M.ia+x@googlemail.com", "mia@gmail.com"),
    ("m.ia@outlook.com", "m.ia@outlook.com"),
])
def test_email_key(email, key):
    assert email_key(email) == key


def test_same_person_emails():
    assert same_person_emails(["mia@gmail.com", "ben@gmail.com", "m.i.a+1@gmail.com"], "MIA@gmail.com") == [
        "mia@gmail.com", "m.i.a+1@gmail.com"]
