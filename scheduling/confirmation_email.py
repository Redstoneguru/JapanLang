"""The "please confirm your free trial" email. It can be sent to any address a visitor
types, so it goes through the limits on emails strangers can make us send, and a short
wait between sends so pressing "Resend" again and again doesn't use those limits up."""

from django.core.cache import cache

from deliverability.guard import TOO_MANY_TO_ADDRESS, UnaskedEmailGuard

from .emails import LessonMailer
from .models import Lesson


class ConfirmationEmail:
    SENT, TOO_SOON, TOO_MANY, BLOCKED = "sent", "too_soon", "too_many", "blocked"
    WAIT_SECONDS = 60

    def __init__(self, lesson: Lesson):
        self.lesson = lesson

    def send(self) -> str:
        """Send it if allowed and say what happened: SENT; TOO_SOON (one went out under a minute
        ago); TOO_MANY (this address has had today's share); BLOCKED (bounced before, or the
        site's daily limit)."""
        if cache.get(self._recent_key()):
            return self.TOO_SOON
        guard = UnaskedEmailGuard(self.lesson.prospect.email)
        if not guard.allows():
            return self.TOO_MANY if guard.why_not() == TOO_MANY_TO_ADDRESS else self.BLOCKED
        LessonMailer(self.lesson).send("confirm", notify_tutor=False)
        cache.set(self._recent_key(), True, self.WAIT_SECONDS)
        return self.SENT

    def _recent_key(self) -> str:
        return f"trial-confirm-sent:{self.lesson.pk}:{self.lesson.prospect.email.lower()}"
