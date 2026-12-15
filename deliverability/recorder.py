"""Turns Anymail tracking events into EmailProblem rows (only the ones worth a warning)."""

from anymail.signals import AnymailTrackingEvent, EventType, RejectReason
from django.utils import timezone

from .models import EmailProblem

# Postmark sends soft bounces as "bounced" too; they usually clear up on their own.
TEMPORARY_BOUNCES = {"SoftBounce", "Transient", "DnsError"}


def problem_kind(event: AnymailTrackingEvent) -> str | None:
    """The kind of problem this event shows, or None when it needs no warning."""
    if event.event_type == EventType.COMPLAINED:
        return EmailProblem.Kind.COMPLAINED
    if event.event_type == EventType.BOUNCED and _bounce_type(event) not in TEMPORARY_BOUNCES:
        return EmailProblem.Kind.BOUNCED
    if event.event_type == EventType.REJECTED and event.reject_reason == RejectReason.INVALID:
        return EmailProblem.Kind.BOUNCED
    return None


def _bounce_type(event: AnymailTrackingEvent) -> str:
    return (event.esp_event or {}).get("Type", "")


def record(event: AnymailTrackingEvent) -> EmailProblem | None:
    """Saves the event as a problem if it is one with an address; a repeated event is saved once."""
    kind = problem_kind(event)
    if not kind or not event.recipient:
        return None
    event_id = event.event_id or ""
    if event_id and EmailProblem.objects.filter(event_id=event_id).exists():
        return None
    return EmailProblem.objects.create(email=event.recipient.strip().lower(), kind=kind, event_id=event_id,
                                       **_texts(event), occurred_at=event.timestamp or timezone.now())


def _texts(event: AnymailTrackingEvent) -> dict:
    return {"description": (event.description or "")[:300], "details": event.mta_response or ""}
