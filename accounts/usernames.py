"""Suggest a username from a person's name, e.g. "Mia Tanaka" -> "mia.tanaka".

Used to prefill the new-student form when turning a trial booking into a
student; the tutor can still edit it. Keeps only characters Django allows in
usernames (letters in any script, digits and @ . + - _), and adds a number if
the name is already taken ("mia.tanaka2").
"""

import re
import unicodedata

from .models import User

MAX_LENGTH = User._meta.get_field("username").max_length
NOT_ALLOWED = re.compile(r"[^\w.@+-]")


def clean_username(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).strip().lower()
    text = NOT_ALLOWED.sub("", re.sub(r"\s+", ".", text))
    return re.sub(r"\.{2,}", ".", text).strip(".-_")[: MAX_LENGTH - 4]


def is_taken(username: str) -> bool:
    return User.objects.filter(username__iexact=username).exists()


def suggest_username(name: str, email: str = "") -> str:
    """A free username from the name (or the email's first part if the name has nothing usable)."""
    base = clean_username(name) or clean_username(email.split("@")[0])
    if not base:
        return ""
    candidate, number = base, 1
    while is_taken(candidate):
        number += 1
        candidate = f"{base}{number}"
    return candidate
