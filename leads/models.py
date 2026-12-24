import uuid
from datetime import date, datetime, timedelta

from django.conf import settings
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
    first_name = models.CharField(max_length=60, blank=True, help_text="Blank since the free-guide form asks for email only.")
    guide = models.CharField(max_length=60, help_text="Slug of the PDF they asked for (leads/guides.py), or \"app\" for a flashcard sign-up.")
    marketing_consent = models.BooleanField(default=False, help_text="Ticked the email box (leads/consent.py). Cleared when they unsubscribe.")
    consent_at = models.DateTimeField(null=True, blank=True)
    consent_pending = models.BooleanField(default=False, help_text="Ticked the box, but hasn't clicked the emailed link since.")
    utm_source = models.CharField(max_length=100, blank=True)
    utm_medium = models.CharField(max_length=100, blank=True)
    utm_campaign = models.CharField(max_length=100, blank=True)
    account = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="leads",
        help_text="Their account, once we know it's theirs (accounts/identity.py).",
    )
    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["email", "guide"], name="unique_lead_per_guide")]

    def __str__(self):
        return f"{self.first_name} <{self.email}> · {self.guide}".strip()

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
        A confirmed lead keeps its name, a blank name never wipes one, and a ticked box waits
        for the emailed link."""
        lead, _ = cls.objects.get_or_create(email=email.strip().lower(), guide=guide, defaults=utm)
        if first_name and not lead.is_confirmed:
            lead.first_name = first_name
        lead.consent_pending = lead.consent_pending or (consent and not lead.marketing_consent)
        lead.save()
        return lead


class FunnelCount(models.Model):
    """How many times a step of the sign-up funnel happened each day. Counts only, no
    personal details, so steps before sign-up (e.g. picking decks) can be measured."""

    class Event(models.TextChoices):
        VISIT = "visit", "Visited a public page (once per browser session)"
        STARTED_NEW = "started_new", "Said they're brand new on /start/"
        STARTED_KNOWING_KANA = "started_knowing_kana", "Said they read some hiragana on /start/"
        PICKED_DECKS = "picked_decks", "Picked decks to start with"
        SIGNED_UP_WITH_PICKS = "signed_up_with_picks", "Signed up after picking decks"
        LOGGED_IN_WITH_PICKS = "logged_in_with_picks", "Logged in to an existing account after picking decks"
        TRIAL_MORE_CARDS = "trial_more_cards", "Tapped Later for more free cards"
        SIGNED_UP_AFTER_MORE_CARDS = "signed_up_after_more", "Signed up after more than the first free cards"

    day = models.DateField()
    event = models.CharField(max_length=30, choices=Event.choices)
    utm_source = models.CharField(max_length=100, blank=True, default="")
    utm_campaign = models.CharField(max_length=100, blank=True, default="")
    count = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-day", "event"]
        constraints = [
            models.UniqueConstraint(fields=["day", "event", "utm_source", "utm_campaign"], name="unique_funnel_count"),
        ]

    def __str__(self):
        return f"{self.day} {self.get_event_display()}: {self.count}"

    @classmethod
    def add(cls, event: str, utm: dict | None = None) -> None:
        """One more of this event today, under the post (UTM tags) that brought them, if known."""
        tags = {key: (utm or {}).get(key, "").lower() for key in ("utm_source", "utm_campaign")}
        row, _ = cls.objects.get_or_create(day=timezone.localdate(), event=event, **tags)
        cls.objects.filter(pk=row.pk).update(count=models.F("count") + 1)


class NudgeState(models.Model):
    """What a free learner has been shown, so nudges to book a trial stay rare: one a day,
    each milestone once, and the home page bar stays away for a week after it's closed."""

    BAR_STAYS_CLOSED = timedelta(days=7)

    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="nudge_state")
    shown_on = models.DateField(null=True, blank=True, help_text="Their study day the last nudge was shown.")
    shown_kind = models.CharField(max_length=30, blank=True, default="")
    bar_closed_at = models.DateTimeField(null=True, blank=True)
    milestones = models.JSONField(default=list, blank=True, help_text="Milestones already congratulated.")

    def __str__(self):
        return f"Nudges for {self.user}"

    @classmethod
    def for_user(cls, user) -> "NudgeState":
        return cls.objects.get_or_create(user=user)[0]

    def shown_today(self, today: date) -> bool:
        return self.shown_on == today

    def may_show(self, kind: str, today: date, repeatable: bool = False) -> bool:
        """Nothing else shown today; a repeatable one (e.g. on a page they reload) may show again."""
        return not self.shown_today(today) or (repeatable and self.shown_kind == kind)

    def record(self, kind: str, today: date, milestone: str = "") -> None:
        self.shown_on, self.shown_kind = today, kind
        if milestone and milestone not in self.milestones:
            self.milestones = [*self.milestones, milestone]
        self.save()

    def bar_closed(self, now: datetime) -> bool:
        return self.bar_closed_at is not None and now < self.bar_closed_at + self.BAR_STAYS_CLOSED

    def close_bar(self, now: datetime) -> None:
        self.bar_closed_at = now
        self.save(update_fields=["bar_closed_at"])


class FollowUp(models.Model):
    """Where one person is in the follow-up emails after a free guide (leads/follow_up.py).
    One row per inbox (scheduling/email_keys.py), however many guides they asked for, so
    nobody gets the sequence twice."""

    class Ending(models.TextChoices):
        FINISHED = "finished", "Got every email"
        TRIAL = "trial", "Booked a trial"
        STUDENT = "student", "Became a student"
        UNSUBSCRIBED = "unsubscribed", "Unsubscribed"
        BOUNCED = "bounced", "Bounced or marked as spam"

    email_key = models.CharField(max_length=254, unique=True, help_text="Their address as scheduling/email_keys.py spells it.")
    last_day = models.PositiveSmallIntegerField(default=0, help_text="Day of the last email sent or skipped (0: none yet).")
    last_sent_at = models.DateTimeField(null=True, blank=True)
    sent_count = models.PositiveSmallIntegerField(default=0)
    ended_at = models.DateTimeField(null=True, blank=True)
    ending = models.CharField(max_length=20, choices=Ending.choices, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Follow-ups to {self.email_key}: day {self.last_day}"

    @property
    def has_ended(self) -> bool:
        return self.ended_at is not None

    def passed(self, day: int, now: datetime, sent: bool) -> None:
        """The email for `day` went out (or was skipped as too late)."""
        self.last_day = day
        if sent:
            self.last_sent_at, self.sent_count = now, self.sent_count + 1
        self.save(update_fields=["last_day", "last_sent_at", "sent_count"])

    def end(self, ending: str, now: datetime) -> None:
        self.ended_at, self.ending = now, ending
        self.save(update_fields=["ended_at", "ending"])
