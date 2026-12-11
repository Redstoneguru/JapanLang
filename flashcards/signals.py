from django.conf import settings
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import DeckEnrollment


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def give_new_users_default_decks(sender, instance, created, raw=False, **kwargs):
    """Every new account starts with the default deck(s) (Hiragana) in 'My decks'."""
    if created and not raw:
        DeckEnrollment.enroll_defaults(instance)
