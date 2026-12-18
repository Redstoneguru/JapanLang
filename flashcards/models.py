from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class DeckQuerySet(models.QuerySet):
    def live(self):
        return self.filter(deleted_at__isnull=True)

    def visible_to(self, user):
        """Library decks are visible to everyone; personal decks to their owner.
        The tutor can see every deck (to review what students made)."""
        if user.is_tutor:
            return self
        return self.filter(Q(is_library=True) | Q(owner=user))


class LiveDeckManager(models.Manager.from_queryset(DeckQuerySet)):
    """Decks that haven't been deleted. A deleted deck someone studied stays in the database,
    hidden, so its review history (and every stat built on it) is kept."""

    def get_queryset(self):
        return super().get_queryset().live()


class Deck(models.Model):
    """A set of flashcards. Library decks are the premade ones every student sees."""

    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="decks"
    )
    is_library = models.BooleanField(
        default=False, help_text="Premade deck shown to every student. Only the tutor can edit these."
    )
    category = models.CharField(max_length=50, blank=True, help_text="e.g. Kana, Vocabulary, Grammar, JLPT N5")
    is_default = models.BooleanField(
        default=False, help_text="New students start with this library deck already in 'My decks'."
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    deleted_at = models.DateTimeField(
        null=True, blank=True, help_text="Deleted, but kept hidden because someone studied it (their history stays)."
    )

    objects = LiveDeckManager()
    all_objects = DeckQuerySet.as_manager()  # deleted ones too

    class Meta:
        ordering = ["-is_library", "category", "title"]

    def __str__(self):
        return self.title

    def can_edit(self, user):
        if user.is_tutor:
            return True
        return not self.is_library and self.owner_id == user.id

    def remove(self) -> None:
        """Deletes the deck. If anyone studied it, it's only hidden, so their reviews stay."""
        if not self.reviews.exists():
            self.delete()
            return
        self.deleted_at = timezone.now()
        self.save(update_fields=["deleted_at"])
        self.enrollments.update(active=False)


class DeckEnrollment(models.Model):
    """A deck the student has added to 'My decks'. Only enrolled decks feed the
    combined Review and New sessions. Removing a deck sets `active=False`, so the
    student's progress is kept if they add it back."""

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="enrollments")
    deck = models.ForeignKey(Deck, on_delete=models.CASCADE, related_name="enrollments")
    active = models.BooleanField(default=True)
    added_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["student", "deck"], name="unique_enrollment")]

    @classmethod
    def enroll(cls, student, deck):
        obj, created = cls.objects.get_or_create(student=student, deck=deck)
        if not created and not obj.active:
            obj.active = True
            obj.added_at = timezone.now()
            obj.save(update_fields=["active", "added_at"])
        return obj

    @classmethod
    def enroll_defaults(cls, student):
        for deck in Deck.objects.filter(is_library=True, is_default=True):
            cls.enroll(student, deck)


class Card(models.Model):
    deck = models.ForeignKey(Deck, on_delete=models.CASCADE, related_name="cards")
    front = models.CharField(max_length=500, help_text="Usually the Japanese side.")
    reading = models.CharField(max_length=500, blank=True, help_text="Kana reading / romaji, shown with the answer.")
    back = models.CharField(max_length=500, help_text="Meaning / answer.")
    notes = models.TextField(blank=True, help_text="Example sentence, mnemonic, etc.")
    position = models.PositiveIntegerField(default=0)
    # Removing a card from a deck only deactivates it, so its review history
    # (and your stats) are never lost.
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["position", "id"]

    def __str__(self):
        return f"{self.front} → {self.back}"


class CardState(models.Model):
    """One student's FSRS memory state for one card (see flashcards/srs.py)."""

    class FSRSState(models.IntegerChoices):
        LEARNING = 1, "Learning"
        REVIEW = 2, "Review"
        RELEARNING = 3, "Relearning"

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="card_states")
    card = models.ForeignKey(Card, on_delete=models.CASCADE, related_name="states")
    fsrs_state = models.PositiveSmallIntegerField(choices=FSRSState.choices, default=FSRSState.LEARNING)
    step = models.PositiveSmallIntegerField(null=True, blank=True, help_text="Position in the learning steps.")
    stability = models.FloatField(null=True, blank=True, help_text="Days until recall probability falls to ~90%.")
    difficulty = models.FloatField(null=True, blank=True, help_text="1 (easy) to 10 (hard) for this student.")
    interval_days = models.FloatField(default=0, help_text="Days between the last review and the next due date.")
    reps = models.PositiveIntegerField(default=0, help_text="Successful reviews in a row.")
    lapses = models.PositiveIntegerField(default=0, help_text="Times the card was forgotten after being learned.")
    total_reviews = models.PositiveIntegerField(default=0)
    due_at = models.DateTimeField(default=timezone.now)
    last_reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["student", "card"], name="unique_student_card_state")]
        indexes = [models.Index(fields=["student", "due_at"])]


class StudySession(models.Model):
    """One sitting of study. Gives you 'how long / how often' data per student."""

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="study_sessions")
    class Mode(models.TextChoices):
        NEW = "new", "New cards"
        REVIEW = "review", "Review"
        PRACTICE = "practice", "Extra practice"

    deck = models.ForeignKey(Deck, null=True, on_delete=models.SET_NULL, related_name="sessions")
    # Combined New/Review sessions have no deck; Extra practice is per deck.
    # Sessions from before the three modes existed are stored as "due" or "all".
    mode = models.CharField(max_length=10, default=Mode.REVIEW)
    started_at = models.DateTimeField(default=timezone.now)
    ended_at = models.DateTimeField(null=True, blank=True)
    # The free cards a visitor studied before they had an account, saved at sign-up
    # (accounts/trial_cards.py). They don't use up that day's new-card limit.
    # db_default: the old app version can still start sessions while a deploy is migrating.
    from_free_trial = models.BooleanField(default=False, db_default=False)

    class Meta:
        ordering = ["-started_at"]

    @property
    def duration_seconds(self):
        end = self.ended_at or self.last_activity
        return max(0, (end - self.started_at).total_seconds()) if end else 0

    @property
    def last_activity(self):
        last = self.reviews.order_by("-reviewed_at").values_list("reviewed_at", flat=True).first()
        return last


class Review(models.Model):
    """An append-only log of every single flashcard rep.

    This is the table to mine for tutor insights and, later, ML models
    (difficulty prediction, personalised scheduling, etc.). Never update rows here.
    """

    class Rating(models.IntegerChoices):
        AGAIN = 1, "Again"
        HARD = 2, "Hard"
        GOOD = 3, "Good"
        EASY = 4, "Easy"

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews")
    card = models.ForeignKey(Card, on_delete=models.CASCADE, related_name="reviews")
    deck = models.ForeignKey(Deck, on_delete=models.CASCADE, related_name="reviews")
    session = models.ForeignKey(StudySession, null=True, blank=True, on_delete=models.SET_NULL, related_name="reviews")
    rating = models.PositiveSmallIntegerField(choices=Rating.choices)
    response_ms = models.PositiveIntegerField(null=True, blank=True, help_text="Time from showing the card to answering.")
    was_new = models.BooleanField(default=False)
    is_practice = models.BooleanField(
        default=False, help_text="Extra practice: logged for stats, but didn't change the FSRS schedule."
    )
    # db_default: the old app version can still save reviews while a deploy is migrating.
    reading_shown = models.BooleanField(
        default=False, db_default=False,
        help_text="The student revealed the reading before flipping the card (a hint).",
    )
    # Scheduler state before/after, so the history can be replayed or re-modelled later.
    interval_before = models.FloatField(default=0)
    interval_after = models.FloatField(default=0)
    stability_before = models.FloatField(null=True, blank=True)
    stability_after = models.FloatField(null=True, blank=True)
    difficulty_before = models.FloatField(null=True, blank=True)
    difficulty_after = models.FloatField(null=True, blank=True)
    retrievability = models.FloatField(
        null=True, blank=True,
        help_text="FSRS's predicted chance of recall at review time. Compare with the actual answer to measure accuracy.",
    )
    # Only set on reviews made under the original SM-2 scheduler (kept as history).
    ease_before = models.FloatField(null=True, blank=True)
    ease_after = models.FloatField(null=True, blank=True)
    reviewed_at = models.DateTimeField(default=timezone.now, db_index=True)
    # The study page's id for this answer, so a retry after a lost reply is saved only once.
    client_id = models.UUIDField(null=True, blank=True, editable=False)

    class Meta:
        ordering = ["-reviewed_at"]
        indexes = [models.Index(fields=["student", "reviewed_at"]), models.Index(fields=["student", "card"])]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "client_id"], condition=Q(client_id__isnull=False), name="unique_review_client_id"
            ),
        ]

    @property
    def correct(self):
        return self.rating >= self.Rating.HARD  # "Hard" = recalled with effort, counts as correct


class CardNote(models.Model):
    """A student's own note on a card, in any deck they can see (library decks too, which
    only the tutor can edit). Shown only to that student, on the back of the card."""

    MAX_LENGTH = 2000

    student = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="card_notes")
    card = models.ForeignKey(Card, on_delete=models.CASCADE, related_name="student_notes")
    text = models.TextField(max_length=MAX_LENGTH)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["student", "card"], name="unique_card_note")]

    def __str__(self):
        return f"{self.student} on {self.card}"

    @classmethod
    def save_for(cls, student, card, text: str) -> str:
        """Save (or with empty text, delete) the student's note. Returns the saved text."""
        text = text.strip()
        if not text:
            cls.objects.filter(student=student, card=card).delete()
            return ""
        cls.objects.update_or_create(student=student, card=card, defaults={"text": text})
        return text

    @classmethod
    def lookup(cls, student, cards) -> dict[int, str]:
        """{card id: note text} for the given cards."""
        notes = cls.objects.filter(student=student, card__in=[c.pk for c in cards])
        return dict(notes.values_list("card_id", "text"))
