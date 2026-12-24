"""Postmark's own unsubscribe reports (e.g. someone unsubscribed through Postmark's link,
or a spam complaint on the Broadcast stream) withdraw the lead's email consent too."""

from anymail.signals import EventType, tracking
from django.dispatch import receiver

from .unsubscribe import unsubscribe

STOPS_EMAIL = {EventType.UNSUBSCRIBED, EventType.COMPLAINED}


@receiver(tracking, dispatch_uid="leads.unsubscribe_on_report")
def unsubscribe_on_report(sender, event, esp_name, **kwargs):
    if event.event_type in STOPS_EMAIL and event.recipient:
        unsubscribe(event.recipient)
