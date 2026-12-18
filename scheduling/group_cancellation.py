"""One email per person when the tutor cancels several of their lessons at once (cancelling
the lessons inside time off), listing every date, instead of one email per lesson."""

import logging

from config.branded_email import BrandedEmail
from config.mail import tagged

from .emails import LessonMailer, greeting_name, manage_url, reply_to_addresses, tutor_name
from .feed import cancelled_lessons
from .models import BookingSettings, Lesson
from .zones import in_zone, zone

logger = logging.getLogger(__name__)
SUBJECT = "Some of your Japanese lessons are cancelled"


def by_attendee(lessons: list[Lesson]) -> list[list[Lesson]]:
    """The lessons grouped per person (a student, or a prospect's email), in date order."""
    groups: dict[tuple, list[Lesson]] = {}
    for lesson in sorted(lessons, key=lambda lesson: lesson.start):
        key = ("student", lesson.student_id) if lesson.student_id else ("email", lesson.attendee_email.lower())
        groups.setdefault(key, []).append(lesson)
    return list(groups.values())


class GroupCancellationMailer:
    def __init__(self, lessons):
        self.groups = by_attendee(list(lessons))

    def send(self) -> int:
        """Returns how many people were emailed."""
        return sum(self._send_to(group) for group in self.groups)

    def _send_to(self, group: list[Lesson]) -> bool:
        if len(group) == 1:  # the usual cancellation email
            return LessonMailer(group[0]).send("cancelled", notify_tutor=False)
        try:
            self.message(group).send()
            return True
        except Exception:  # the lessons stay cancelled; the error is in the log
            logger.exception("Couldn't send the cancellations email for lessons %s", [lesson.pk for lesson in group])
            return False

    def message(self, group: list[Lesson]):
        first = group[0]
        email = BrandedEmail("scheduling/emails/lessons_cancelled", self.context(group))
        msg = email.message(SUBJECT, [first.attendee_email], reply_to_addresses())
        msg.attach("lessons.ics", cancelled_lessons(group), "text/calendar")
        return tagged(msg, "cancelled-several")

    def context(self, group: list[Lesson]) -> dict:
        zone_name = group[0].attendee_time_zone or BookingSettings.load().time_zone
        return {"lesson": group[0], "greeting_name": greeting_name(group[0]), "times": [in_zone(lesson.start, zone_name) for lesson in group],
                "tz": zone(zone_name).key, "manage_url": manage_url(group[0]), "tutor_name": tutor_name()}
