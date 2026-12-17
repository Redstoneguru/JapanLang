"""One person behind different spellings of an email, for the one-free-trial rule."""

import pytest

from scheduling.email_keys import email_key, reaches_same_inbox, same_inbox, same_person_emails
from scheduling.models import Prospect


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


@pytest.mark.django_db
def test_same_inbox_finds_every_spelling_and_nothing_else():
    for email in ("mia@gmail.com", "M.ia+trial@googlemail.com", "ben@gmail.com", "mia@outlook.com"):
        Prospect.objects.create(name="x", email=email)
    found = same_inbox(Prospect.objects.all(), "m.i.a@gmail.com").values_list("email", flat=True)
    assert sorted(found) == ["M.ia+trial@googlemail.com", "mia@gmail.com"]


@pytest.mark.django_db
def test_same_inbox_of_a_blank_email_is_nothing():
    Prospect.objects.create(name="x", email="mia@gmail.com")
    assert not same_inbox(Prospect.objects.all(), "").exists()


@pytest.mark.django_db
def test_same_inbox_keeps_the_querysets_own_filter():
    Prospect.objects.create(name="Mia", email="mia@gmail.com")
    assert not same_inbox(Prospect.objects.filter(name="Ben"), "mia@gmail.com").exists()


@pytest.mark.parametrize("first, second, same", [
    ("mia@gmail.com", "M.ia+x@googlemail.com", True), ("mia@example.com", "MIA@example.com", True),
    ("mia@example.com", "ben@example.com", False), ("", "", False), ("mia@example.com", "", False),
])
def test_reaches_same_inbox(first, second, same):
    assert reaches_same_inbox(first, second) is same
