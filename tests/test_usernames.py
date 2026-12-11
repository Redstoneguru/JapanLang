"""Usernames suggested from the name a prospect typed when booking a trial."""

import pytest
from django.contrib.auth import get_user_model

from accounts.usernames import clean_username, suggest_username

User = get_user_model()
pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("name, expected", [
    ("Mia Tanaka", "mia.tanaka"),
    ("  Mia   Tanaka  ", "mia.tanaka"),
    ("Mary-Jane O'Brien", "mary-jane.obrien"),
    ("José", "josé"),
    ("田中 ミア", "田中.ミア"),
    ("Ｍｉａ", "mia"),  # full-width letters
    ("Dr. Mia (Tanaka)", "dr.mia.tanaka"),
    ("!!!", ""),
])
def test_clean_username(name, expected):
    assert clean_username(name) == expected


def test_suggestion_is_a_valid_django_username():
    user = User(username=suggest_username("Mary-Jane O'Brien"))
    user.set_unusable_password()
    user.full_clean(exclude=["password"])


def test_taken_names_get_a_number():
    User.objects.create_user("mia.tanaka")
    User.objects.create_user("Mia.Tanaka2")  # case doesn't matter
    assert suggest_username("Mia Tanaka") == "mia.tanaka3"


def test_falls_back_to_email_then_nothing():
    assert suggest_username("!!!", "mtanaka@example.com") == "mtanaka"
    assert suggest_username("", "") == ""


def test_long_names_are_trimmed():
    assert len(suggest_username("a" * 300)) <= 150
