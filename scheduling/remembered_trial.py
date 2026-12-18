"""Remember a visitor's free trial in their browser, so the public pages can show
"You're booked" with a link back to it (until they clear their cookies).

The cookie holds the trial's private manage link token, signed so it can't be edited,
and is set whenever they open that page (every booking ends there, and so does the
confirmation link). It's only shown while the trial is still ahead of them, and it expires
when the trial ends. Someone signed in only sees a trial that is theirs.
"""

import uuid
from datetime import datetime, timedelta

from django.conf import settings
from django.utils import timezone

from .email_keys import reaches_same_inbox
from .models import Lesson
from .trials import CONFIRM_LINK_WORKS_FOR

COOKIE = "my_trial"
SALT = "scheduling.my-trial"
KEEP_FOR = timedelta(days=60)


def remember_trial(response, lesson: Lesson) -> None:
    """Kept until the trial is over (at most KEEP_FOR), so it doesn't linger on a shared computer."""
    response.set_signed_cookie(
        COOKIE, str(lesson.manage_token), salt=SALT, max_age=_seconds_left(lesson, timezone.now()),
        httponly=True, samesite="Lax", secure=settings.SESSION_COOKIE_SECURE,
    )


def _seconds_left(lesson: Lesson, now: datetime) -> int:
    return int(max(timedelta(0), min(KEEP_FOR, lesson.end - now)).total_seconds())


def forget_trial(response) -> None:
    """Logging out ends what this browser knows about a trial, so the next person on a
    shared computer doesn't see it (or the email it was booked with)."""
    response.delete_cookie(COOKIE, samesite="Lax")


def remembered_trial(request) -> Lesson | None:
    """Their trial if it's still to come (booked, or waiting for its confirmation click). Not
    for someone signed in whose account it isn't: the browser may be shared."""
    token = _token(request)
    lesson = Lesson.objects.filter(manage_token=token, kind=Lesson.Kind.TRIAL).first() if token else None
    ok = lesson and still_ahead(lesson, timezone.now()) and belongs_to(lesson, request.user)
    return lesson if ok else None


def belongs_to(lesson: Lesson, user) -> bool:
    """Anyone not signed in, or an account the trial was booked from or under its email."""
    if not user.is_authenticated:
        return True
    return lesson.prospect.account_id == user.pk or reaches_same_inbox(lesson.prospect.email, user.email)


def _token(request) -> uuid.UUID | None:
    try:
        return uuid.UUID(request.get_signed_cookie(COOKIE, default="", salt=SALT))
    except ValueError:
        return None


def still_ahead(lesson: Lesson, now: datetime) -> bool:
    if lesson.is_scheduled:
        return lesson.end > now
    return lesson.is_pending and lesson.hold_until + CONFIRM_LINK_WORKS_FOR > now and lesson.end > now
