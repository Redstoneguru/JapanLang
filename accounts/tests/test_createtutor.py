"""python manage.py createtutor: asks for an email and checks the password against the rules."""

from unittest.mock import patch

import pytest
from django.core.management import CommandError, call_command

from accounts.models import User

pytestmark = pytest.mark.django_db


def run(password="Sumi-Ink-2027", again=None, email="tina@example.com", username="tina"):
    with patch("getpass.getpass", side_effect=[password, again or password]):
        call_command("createtutor", username=username, name="Tina先生", email=email)


def test_makes_a_confirmed_tutor_with_an_email():
    run()
    tutor = User.objects.get(username="tina")
    assert tutor.is_tutor and tutor.is_superuser and tutor.email == "tina@example.com" and tutor.email_confirmed
    assert tutor.check_password("Sumi-Ink-2027")


@pytest.mark.parametrize("password", ["short", "password123", "12345678901"])
def test_a_weak_password_is_refused(password):
    with pytest.raises(CommandError):
        run(password)
    assert not User.objects.exists()


def test_a_bad_or_taken_email_is_refused():
    with pytest.raises(CommandError):
        run(email="not-an-email")
    User.objects.create_user("kai", email="kai@example.com")
    with pytest.raises(CommandError):
        run(email="KAI@example.com")


def test_passwords_must_match():
    with pytest.raises(CommandError):
        run(again="Something-Else-1")
