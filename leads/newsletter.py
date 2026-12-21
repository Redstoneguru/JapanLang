"""The second newsletter ask: one click on the download page, for anyone who confirmed a
guide without ticking the weekly-lesson box. Their email is already confirmed, so the yes
counts straight away (no emailed link needed, unlike the tick on the form)."""

from .models import Lead


def already_subscribed(email: str) -> bool:
    """Said yes on any guide or the flashcard sign-up, so don't ask again."""
    return Lead.objects.filter(email=email, marketing_consent=True).exists()


def should_ask(lead: Lead) -> bool:
    """Not if they ticked the box (it counts once confirmed) or already said yes elsewhere."""
    return not lead.consent_pending and not already_subscribed(lead.email)


def subscribe(lead: Lead) -> None:
    lead.give_consent()
    lead.save(update_fields=["marketing_consent", "consent_at"])
