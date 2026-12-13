from django.contrib import messages
from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver

from leads.models import FunnelCount

from .deck_choice import DeckChoice


@receiver(user_logged_in)
def add_picked_decks(sender, request, user, **kwargs):
    """Someone who picked decks on /start/, then logged in to an account they already had,
    gets those decks added (sign-up handles new accounts itself, before logging in)."""
    if request is None or not hasattr(request, "session") or not DeckChoice(request).exists():
        return
    decks = DeckChoice(request).add_to(user)
    FunnelCount.add(FunnelCount.Event.LOGGED_IN_WITH_PICKS)
    if decks:
        messages.success(request, "Added " + _names(decks) + " to your decks.")


def _names(decks) -> str:
    titles = [d.title for d in decks]
    return titles[0] if len(titles) == 1 else ", ".join(titles[:-1]) + " and " + titles[-1]
