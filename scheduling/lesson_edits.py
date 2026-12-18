"""Who hears about a tutor's edit to a lesson on its own page.

A new start time is "changed" (it has moved); a new length or meeting link is "updated".
Giving the lesson to another student tells the first one it's cancelled and the second
one it's booked, since each would otherwise be expecting the wrong thing.
"""

from dataclasses import dataclass
from datetime import datetime

from .emails import LessonMailer
from .models import Lesson


@dataclass(frozen=True)
class LessonSnapshot:
    """What attendees were last told about a lesson."""

    start: datetime
    end: datetime
    meeting_link: str
    student_id: int | None

    @classmethod
    def of(cls, lesson: Lesson) -> "LessonSnapshot":
        return cls(lesson.start, lesson.end, lesson.meeting_link, lesson.student_id)


class LessonEditNotifier:
    def __init__(self, lesson: Lesson, before: LessonSnapshot):
        self.lesson, self.before = lesson, before

    def event(self) -> str | None:
        """The email the (same) attendee should get, if any."""
        if self.lesson.start != self.before.start:
            return "changed"
        details = (self.lesson.end, self.lesson.meeting_link)
        return "updated" if details != (self.before.end, self.before.meeting_link) else None

    def send(self) -> None:
        if self.lesson.student_id != self.before.student_id:
            return self._send_reassigned()
        event = self.event()
        if event:
            LessonMailer(self.lesson).send(event, notify_tutor=False)

    def _send_reassigned(self) -> None:
        if self.before.student_id is not None:
            LessonMailer(self._as_it_was()).send("cancelled", notify_tutor=False)
        LessonMailer(self.lesson).send("booked", notify_tutor=False)

    def _as_it_was(self) -> Lesson:
        """An unsaved copy of the lesson as the first student knew it, for their email."""
        return Lesson(pk=self.lesson.pk, kind=self.lesson.kind, start=self.before.start, end=self.before.end,
                      meeting_link=self.before.meeting_link, student_id=self.before.student_id,
                      manage_token=self.lesson.manage_token, status=Lesson.Status.CANCELLED)
