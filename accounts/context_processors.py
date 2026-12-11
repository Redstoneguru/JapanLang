from .impersonation import Impersonation


def impersonation(request):
    """Adds `impersonator` (the tutor) to every page while they're viewing as a student."""
    if not Impersonation.is_active(request):
        return {}
    return {"impersonator": Impersonation.impersonator(request)}
