"""A free learner's own trial, for their menu link and home page: "Your trial" while one
is coming up, "Book a lesson" after it, "Free trial lesson" before any.

Only their own trials (accounts/identity.py): ones booked from the account, and ones under
its address once it's confirmed. Anyone can sign up with someone else's address, and must
not see that person's trial.
"""

from functools import cached_property

from django.urls import reverse
from django.utils import timezone

from accounts.identity import Person
from scheduling.models import Lesson

TRIAL_LINK = "?utm_source=app&utm_medium=nav&utm_campaign=nav&from=Flashcard%20app"


class LearnerTrial:
    def __init__(self, user, now=None):
        self.user, self.now = user, now or timezone.now()

    def _trials(self):
        return Person(self.user).trials() if self.user.is_learner else Lesson.objects.none()

    @cached_property
    def upcoming(self) -> Lesson | None:
        return self._trials().holding(self.now).filter(end__gt=self.now).order_by("start").first()

    @cached_property
    def past(self) -> Lesson | None:
        return self._trials().scheduled().filter(end__lte=self.now).order_by("-start").first()

    def nav_link(self) -> tuple[str, str]:
        """(label, url) for the learner's menu."""
        if self.upcoming:
            return "Your trial", reverse("trial_manage", args=[self.upcoming.manage_token])
        if self.past:
            return "Book a lesson", reverse("first_lesson", args=[self.past.manage_token])
        return "Free trial lesson", reverse("trial_book") + TRIAL_LINK


def learner_nav(request):
    """Context processor: `trial_nav` (label, url) on every page for a logged-in learner."""
    user = getattr(request, "user", None)
    if not (user and user.is_authenticated and user.is_learner):
        return {}
    return {"trial_nav": LearnerTrial(user).nav_link()}
