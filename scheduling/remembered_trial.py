"""Remember a visitor's free trial in their browser, so the public pages can show
"You're booked" with a link back to it (until they clear their cookies).

The cookie holds the trial's private manage link token, signed so it can't be edited,
and is set whenever they open that page (every booking ends there, and so does the
confirmation link). It's only shown while the trial is still ahead of them.
"""

import uuid
from datetime import datetime, timedelta

from django.conf import settings
from django.utils import timezone

from .models import Lesson
from .trials import CONFIRM_LINK_WORKS_FOR

COOKIE = "my_trial"
SALT = "scheduling.my-trial"
KEEP_FOR = timedelta(days=60)


def remember_trial(response, lesson: Lesson) -> None:
    response.set_signed_cookie(
        COOKIE, str(lesson.manage_token), salt=SALT, max_age=int(KEEP_FOR.total_seconds()),
        httponly=True, samesite="Lax", secure=settings.SESSION_COOKIE_SECURE,
    )


def forget_trial(response) -> None:
    """Logging out ends what this browser knows about a trial, so the next person on a
    shared computer doesn't see it (or the email it was booked with)."""
    response.delete_cookie(COOKIE, samesite="Lax")


def remembered_trial(request) -> Lesson | None:
    """Their trial if it's still to come (booked, or waiting for its confirmation click)."""
    token = _token(request)
    lesson = Lesson.objects.filter(manage_token=token, kind=Lesson.Kind.TRIAL).first() if token else None
    return lesson if lesson and still_ahead(lesson, timezone.now()) else None


def _token(request) -> uuid.UUID | None:
    try:
        return uuid.UUID(request.get_signed_cookie(COOKIE, default="", salt=SALT))
    except ValueError:
        return None


def still_ahead(lesson: Lesson, now: datetime) -> bool:
    if lesson.is_scheduled:
        return lesson.end > now
    return lesson.is_pending and lesson.hold_until + CONFIRM_LINK_WORKS_FOR > now and lesson.end > now
