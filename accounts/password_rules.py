"""Password checks worded for learners, who never see a username (theirs is made from their email)."""

from django.contrib.auth.password_validation import UserAttributeSimilarityValidator


class PersonalInfoValidator(UserAttributeSimilarityValidator):
    """Django's "too similar to your details" check, without naming the username field."""

    def get_error_message(self):
        return "This password is too close to your name or email address. Please pick something less personal."
