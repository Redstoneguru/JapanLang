from anymail.signals import tracking
from django.dispatch import receiver

from .recorder import record


@receiver(tracking, dispatch_uid="deliverability.record_problem")
def record_problem(sender, event, esp_name, **kwargs):
    """Postmark told us about a bounce, complaint or delivery: keep the ones that need a warning."""
    record(event)
