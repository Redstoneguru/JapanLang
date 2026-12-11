"""Let the tutor sign in as a student to see the site exactly as they do.

The tutor really is logged in as the student (so pages, the API and the live
document WebSockets all behave as they would for that student). The tutor's
id is kept in the server-side session so they can switch back without a
password. Everything done while impersonating is saved to the student.
"""

import logging

from django.contrib.auth import login, logout

from .models import User

logger = logging.getLogger(__name__)

SESSION_KEY = "impersonator_id"
BACKEND = "django.contrib.auth.backends.ModelBackend"


class Impersonation:
    @staticmethod
    def can_start(tutor, student) -> bool:
        return (
            tutor.is_tutor
            and student.pk != tutor.pk
            and student.is_student
            and student.is_active
            and not student.is_staff
        )

    @staticmethod
    def is_active(request) -> bool:
        return SESSION_KEY in request.session

    @staticmethod
    def impersonator(request):
        """The tutor behind the current session, or None."""
        pk = request.session.get(SESSION_KEY)
        if pk is None:
            return None
        tutor = User.objects.filter(pk=pk, is_active=True).first()
        return tutor if tutor and tutor.is_tutor else None

    @staticmethod
    def start(request, student):
        tutor = request.user
        login(request, student, backend=BACKEND)  # new session: nothing of the tutor's leaks over
        request.session[SESSION_KEY] = tutor.pk
        logger.info("Impersonation started: %s as %s", tutor.username, student.username)

    @classmethod
    def stop(cls, request):
        """Switch back to the tutor. Returns the tutor, or None if they can't be restored."""
        tutor, student = cls.impersonator(request), request.user
        if tutor is None:
            logout(request)
            return None
        login(request, tutor, backend=BACKEND)  # different user, so the session is flushed
        logger.info("Impersonation stopped: %s back from %s", tutor.username, student.username)
        return tutor
