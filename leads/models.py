import uuid

from django.db import models
from django.utils import timezone


class Lead(models.Model):
    """Someone who asked for a free PDF guide, or signed up for the free flashcards.
    One row per email and guide.

    They get the PDF only after clicking the link we email them (double opt-in).
    Marketing emails need `marketing_consent`, which is a separate, optional tick. It only
    counts once they click the emailed link: until then it waits in `consent_pending`, so
    nobody can sign someone else up by typing in their address.
    """

    APP_SIGNUP = "app"  # `guide` for someone who signed up for the free flashcards instead of a PDF

    email = models.EmailField()
    first_name = models.CharField(max_length=60)
    guide = models.CharField(max_length=60, help_text="Slug of the PDF they asked for (leads/guides.py), or \"app\" for a flashcard sign-up.")
    marketing_consent = models.BooleanField(default=False, help_text="Ticked \"send me lessons and tips\".")
    consent_at = models.DateTimeField(null=True, blank=True)
    consent_pending = models.BooleanField(default=False, help_text="Ticked the box, but hasn't clicked the emailed link since.")
    utm_source = models.CharField(max_length=100, blank=True)
    utm_medium = models.CharField(max_length=100, blank=True)
    utm_campaign = models.CharField(max_length=100, blank=True)
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["email", "guide"], name="unique_lead_per_guide")]

    def __str__(self):
        return f"{self.first_name} <{self.email}> · {self.guide}"

    @property
    def is_confirmed(self) -> bool:
        return self.confirmed_at is not None

    def confirm(self) -> None:
        """They clicked the emailed link: the address is theirs, and a ticked box now counts."""
        self.confirmed_at = self.confirmed_at or timezone.now()
        if self.consent_pending:
            self.give_consent()
        self.consent_pending = False
        self.save(update_fields=["confirmed_at", "marketing_consent", "consent_at", "consent_pending"])

    def give_consent(self) -> None:
        """Ticking the box again never withdraws an earlier yes, and never moves its date."""
        if not self.marketing_consent:
            self.marketing_consent, self.consent_at = True, timezone.now()

    @classmethod
    def record(cls, email: str, guide: str, first_name: str, consent: bool, utm: dict) -> "Lead":
        """The lead for this email and guide, created or updated. UTM tags keep the first visit's.
        A confirmed lead keeps its name, and a ticked box waits for the emailed link."""
        lead, _ = cls.objects.get_or_create(email=email.strip().lower(), guide=guide, defaults=utm)
        if not lead.is_confirmed:
            lead.first_name = first_name
        lead.consent_pending = lead.consent_pending or (consent and not lead.marketing_consent)
        lead.save()
        return lead


class FunnelCount(models.Model):
    """How many times a step of the sign-up funnel happened each day. Counts only, no
    personal details, so steps before sign-up (e.g. picking decks) can be measured."""

    class Event(models.TextChoices):
        PICKED_DECKS = "picked_decks", "Picked decks on /start/"
        SIGNED_UP_WITH_PICKS = "signed_up_with_picks", "Signed up after picking decks"
        LOGGED_IN_WITH_PICKS = "logged_in_with_picks", "Logged in to an existing account after picking decks"

    day = models.DateField()
    event = models.CharField(max_length=30, choices=Event.choices)
    count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-day", "event"]
        constraints = [models.UniqueConstraint(fields=["day", "event"], name="unique_funnel_count")]

    def __str__(self):
        return f"{self.day} {self.get_event_display()}: {self.count}"

    @classmethod
    def add(cls, event: str) -> None:
        row, _ = cls.objects.get_or_create(day=timezone.localdate(), event=event)
        cls.objects.filter(pk=row.pk).update(count=models.F("count") + 1)
