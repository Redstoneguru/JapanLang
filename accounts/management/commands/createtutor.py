"""Create the tutor (you) account, with full admin access.

    python manage.py createtutor

It asks for an email (booking notices go there, and you can log in with it) and a password
that passes the same rules as everyone else's.
"""

import getpass

from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.core.validators import validate_email
from django.utils import timezone

from accounts.models import User


class Command(BaseCommand):
    help = "Create the tutor account (also gets access to /admin)."

    def add_arguments(self, parser):
        parser.add_argument("--username")
        parser.add_argument("--name", help="Name shown to students")
        parser.add_argument("--email", help="Where booking notices go; you can also log in with it")

    def handle(self, *args, **opts):
        username = self._username(opts["username"])
        email = self._email(opts["email"])
        name = opts["name"] or input("Name shown to students (e.g. Justin先生): ").strip()
        user = User(username=username, email=email, display_name=name, role=User.Role.TUTOR,
                    is_staff=True, is_superuser=True, email_confirmed_at=timezone.now())
        user.set_password(self._password(user))
        user.save()
        self.stdout.write(self.style.SUCCESS(f"Tutor account '{username}' created. Log in at /login/."))

    @staticmethod
    def _username(given: str | None) -> str:
        username = given or input("Username: ").strip()
        if not username:
            raise CommandError("A username is required.")
        if User.objects.filter(username__iexact=username).exists():
            raise CommandError(f"User '{username}' already exists.")
        return username

    @staticmethod
    def _email(given: str | None) -> str:
        email = (given or input("Email (booking notices go here): ")).strip().lower()
        try:
            validate_email(email)
        except ValidationError:
            raise CommandError("A valid email is required.")
        if User.objects.filter(email__iexact=email).exists():
            raise CommandError(f"Another account already uses {email}.")
        return email

    @staticmethod
    def _password(user: User) -> str:
        password = getpass.getpass("Password: ")
        if password != getpass.getpass("Password (again): "):
            raise CommandError("Passwords didn't match.")
        try:
            password_validation.validate_password(password, user)
        except ValidationError as error:
            raise CommandError(" ".join(error.messages))
        return password
