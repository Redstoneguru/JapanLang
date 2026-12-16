"""The password check against the learner's own details, worded without "username"."""

import pytest
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from accounts.models import User


def test_a_password_like_their_email_is_refused_without_mentioning_a_username():
    user = User(username="mariatest@gmail.com", email="mariatest@gmail.com", first_name="Maria")
    with pytest.raises(ValidationError) as caught:
        validate_password("mariatest", user)
    text = " ".join(caught.value.messages)
    assert "name or email address" in text and "username" not in text


def test_an_unrelated_password_passes():
    user = User(username="mariatest@gmail.com", email="mariatest@gmail.com", first_name="Maria")
    validate_password("kana-rocks-42", user)
