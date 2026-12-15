"""Which free learners the tutor's pages list. Anyone can sign up, so the lists are capped
to keep those pages quick however many sign-ups there are."""

from datetime import timedelta

from django.utils import timezone

from .models import User

HOME_LIMIT = 10
LIST_LIMIT = 100
ACTIVE_WITHIN = timedelta(days=30)


def _learners():
    return User.objects.filter(role=User.Role.LEARNER, is_active=True)


def recently_active_learners(limit: int = HOME_LIMIT):
    """Learners who logged in during the last 30 days, most recent first (for the home page)."""
    since = timezone.now() - ACTIVE_WITHIN
    return _learners().filter(last_login__gte=since).order_by("-last_login")[:limit]


def newest_learners(limit: int = LIST_LIMIT):
    """The newest sign-ups, and how many learners there are in all (for the Students page)."""
    learners = _learners().order_by("-date_joined")
    return learners[:limit], learners.count()
