"""Which tracking events become problems."""

import pytest
from anymail.signals import AnymailTrackingEvent, EventType, RejectReason

from deliverability.models import EmailProblem
from deliverability.recorder import problem_kind, record

pytestmark = pytest.mark.django_db


def event(event_type, bounce_type="", reject_reason=None, recipient="kai@example.com", event_id="1"):
    return AnymailTrackingEvent(event_type=event_type, esp_event={"Type": bounce_type}, reject_reason=reject_reason,
                                recipient=recipient, event_id=event_id, description="Bad mailbox")


@pytest.mark.parametrize("evt, kind", [
    (event(EventType.BOUNCED, "HardBounce"), EmailProblem.Kind.BOUNCED),
    (event(EventType.COMPLAINED, "SpamComplaint"), EmailProblem.Kind.COMPLAINED),
    (event(EventType.REJECTED, "BadEmailAddress", RejectReason.INVALID), EmailProblem.Kind.BOUNCED),
    (event(EventType.BOUNCED, "SoftBounce"), None),
    (event(EventType.DEFERRED, "Transient"), None),
    (event(EventType.DELIVERED), None),
    (event(EventType.REJECTED, "ManuallyDeactivated", RejectReason.BLOCKED), None),
])
def test_problem_kind(evt, kind):
    assert problem_kind(evt) == kind


def test_record_lowercases_and_fills_the_time():
    problem = record(event(EventType.BOUNCED, "HardBounce", recipient=" Kai@Example.COM "))
    assert problem.email == "kai@example.com" and problem.occurred_at is not None
    assert problem.description == "Bad mailbox"


def test_record_skips_events_without_an_address():
    assert record(event(EventType.BOUNCED, "HardBounce", recipient=None)) is None


def test_events_without_an_id_are_all_kept():
    record(event(EventType.BOUNCED, "HardBounce", event_id=None))
    record(event(EventType.BOUNCED, "HardBounce", event_id=None))
    assert EmailProblem.objects.count() == 2
