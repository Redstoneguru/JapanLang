"""Create the tutor (you) account, with full admin access.

    python manage.py createtutor
"""

import getpass

from django.core.management.base import BaseCommand, CommandError

from accounts.models import User


class Command(BaseCommand):
    help = "Create the tutor account (also gets access to /admin)."

    def add_arguments(self, parser):
        parser.add_argument("--username")
        parser.add_argument("--name", help="Name shown to students")

    def handle(self, *args, **opts):
        username = opts["username"] or input("Username: ").strip()
        if not username:
            raise CommandError("A username is required.")
        if User.objects.filter(username=username).exists():
            raise CommandError(f"User '{username}' already exists.")
        name = opts["name"] or input("Name shown to students (e.g. Justin先生): ").strip()
        password = getpass.getpass("Password: ")
        if password != getpass.getpass("Password (again): "):
            raise CommandError("Passwords didn't match.")
        User.objects.create_user(
            username=username, password=password, display_name=name,
            role=User.Role.TUTOR, is_staff=True, is_superuser=True,
        )
        self.stdout.write(self.style.SUCCESS(f"Tutor account '{username}' created. Log in at /login/."))
