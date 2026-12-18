"""Emails to a student when the tutor starts or stops their weekly lessons, listing the
dates (in the student's own time zone) that were added or cancelled."""

import logging

from django.urls import reverse

from config.branded_email import BrandedEmail
from config.mail import tagged

from .emails import reply_to_addresses, tutor_name
from .feed import site_url
from .zones import in_zone, zone

logger = logging.getLogger(__name__)
SUBJECTS = {"started": "Your weekly Japanese lessons", "stopped": "Your weekly lessons have stopped"}


class SeriesMailer:
    def __init__(self, series, lessons, skipped=()):
        """`skipped`: start times of weeks left out (a clash or time off), to tell them about."""
        self.series, self.lessons, self.skipped = series, list(lessons), list(skipped)

    def context(self) -> dict:
        student = self.series.student
        times = [in_zone(lesson.start, student.time_zone) for lesson in self.lessons]
        skipped = [in_zone(start, student.time_zone) for start in self.skipped]
        return {"student": student, "greeting_name": (student.name or "there").split()[0], "times": times,
                "skipped": skipped,
                "tz": zone(student.time_zone).key,
                "lessons_url": site_url(reverse("my_lessons")), "tutor_name": tutor_name()}

    def message(self, event: str):
        email = BrandedEmail(f"scheduling/emails/series_{event}", self.context())
        return tagged(email.message(SUBJECTS[event], [self.series.student.email], reply_to_addresses()), f"series-{event}")

    def send(self, event: str) -> bool:
        """Sends nothing when there are no dates to tell them about, or they have no email."""
        if not self.lessons or not self.series.student.email:
            return False
        try:
            self.message(event).send()
            return True
        except Exception:  # the calendar change stands; the error is in the log
            logger.exception("Couldn't send the series-%s email for series %s", event, self.series.pk)
            return False
