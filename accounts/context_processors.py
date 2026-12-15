from django.conf import settings

from .impersonation import Impersonation


def impersonation(request):
    """Adds `impersonator` (the tutor) to every page while they're viewing as a student."""
    if not Impersonation.is_active(request):
        return {}
    return {"impersonator": Impersonation.impersonator(request)}


def contact(request):
    """`reply_to`: the address people can write to (REPLY_TO_EMAIL), for footers and help text."""
    return {"reply_to": settings.REPLY_TO_EMAIL}
