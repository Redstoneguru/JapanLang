"""Finding the latest problem for an address, for the warnings on student and prospect pages."""

from .models import EmailProblem


def latest_problem(email: str) -> EmailProblem | None:
    """The most recent bounce or spam complaint for this address (any capitalisation), if any."""
    if not email:
        return None
    return EmailProblem.objects.filter(email=email.strip().lower()).first()
