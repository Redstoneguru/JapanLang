from django.db import models


class EmailProblem(models.Model):
    """An address that hard-bounced or marked our email as spam, as Postmark reported it."""

    class Kind(models.TextChoices):
        BOUNCED = "bounced", "Bounced"
        COMPLAINED = "complained", "Marked as spam"

    email = models.EmailField(db_index=True, help_text="Stored lowercase.")
    kind = models.CharField(max_length=12, choices=Kind.choices)
    description = models.CharField(max_length=300, blank=True, help_text="Postmark's short explanation.")
    details = models.TextField(blank=True, help_text="The receiving mail server's answer, if any.")
    event_id = models.CharField(max_length=64, blank=True, help_text="Postmark's ID, so a repeated report is saved once.")
    occurred_at = models.DateTimeField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-occurred_at"]
        constraints = [
            models.UniqueConstraint(fields=["event_id"], condition=~models.Q(event_id=""), name="unique_problem_event"),
        ]

    def __str__(self):
        return f"{self.email}: {self.get_kind_display()}"
