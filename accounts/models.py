from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.validators import MaxValueValidator
from django.db import models
from django.db.models import Q
from django.db.models.functions import Lower
from django.utils import timezone

from scheduling.zones import zone


def default_new_cards_per_day():
    return settings.FLASHCARDS_NEW_PER_DAY


class User(AbstractUser):
    """A login for either the tutor or a student.

    A custom user model from day one makes it easy to add fields later
    (JLPT goal, time zone, lesson schedule...) without painful migrations.
    """

    class Role(models.TextChoices):
        TUTOR = "tutor", "Tutor"
        STUDENT = "student", "Student"
        LEARNER = "learner", "Learner (free flashcards, no tutor yet)"

    role = models.CharField(max_length=10, choices=Role.choices, default=Role.STUDENT)
    display_name = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True, help_text="Private tutor notes about this student.")
    new_cards_per_day = models.PositiveSmallIntegerField(
        default=default_new_cards_per_day,
        validators=[MaxValueValidator(200)],
        help_text="Most new flashcards learned per day, across all decks. 0 pauses new cards.",
    )

    time_zone = models.CharField(
        max_length=64, blank=True, db_default="", help_text="From their browser when they last logged in or booked."
    )
    email_confirmed_at = models.DateTimeField(
        null=True, blank=True, help_text="When they proved they own the email, by clicking a link we sent there.",
    )

    class Meta(AbstractUser.Meta):
        constraints = [
            # Email login needs one account per address (blank emails are allowed for old accounts).
            models.UniqueConstraint(Lower("email"), condition=~Q(email=""), name="unique_user_email"),
        ]

    @property
    def email_confirmed(self) -> bool:
        return self.email_confirmed_at is not None

    def confirm_email(self) -> None:
        if not self.email_confirmed:
            self.email_confirmed_at = timezone.now()
            self.save(update_fields=["email_confirmed_at"])

    @property
    def study_zone(self):
        """Their own time zone (from their browser), or the server's if we don't know it yet."""
        return zone(self.time_zone)

    @property
    def is_tutor(self):
        return self.role == self.Role.TUTOR or self.is_superuser

    @property
    def is_student(self):
        """Anyone who studies: tutored students and self-serve learners."""
        return not self.is_tutor

    @property
    def is_learner(self):
        """Signed up on their own for the free flashcards. No lessons or notes until they become a student."""
        return self.role == self.Role.LEARNER and not self.is_superuser

    @property
    def name(self):
        return self.display_name or self.get_full_name() or self.username

    def __str__(self):
        return self.name
