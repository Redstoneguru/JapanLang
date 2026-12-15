"""Lessons already booked inside a block of time off: the tutor is warned when adding it,
and can cancel them all in one go, emailing each student or prospect."""

from django.utils import timezone

from .booking import BookingService
from .emails import LessonMailer
from .models import Lesson, TimeOff


def clashing_lessons(block: TimeOff):
    return Lesson.objects.scheduled().overlapping(block.start, block.end).filter(start__gt=timezone.now()).order_by("start")


def with_clashes(blocks) -> list[tuple[TimeOff, list[Lesson]]]:
    """Each upcoming block with the lessons booked inside it, for the settings page."""
    return [(block, list(clashing_lessons(block).select_related("student", "prospect"))) for block in blocks]


def cancel_clashes(block: TimeOff) -> int:
    """Cancel every lesson booked inside the time off and email each attendee. Returns how many."""
    lessons = list(clashing_lessons(block))
    for lesson in lessons:
        BookingService().cancel(lesson, by_tutor=True)
        LessonMailer(lesson).send("cancelled", notify_tutor=False)
    return len(lessons)


def clash_warning(block: TimeOff) -> str:
    count = clashing_lessons(block).count()
    if not count:
        return ""
    return (f"{count} lesson{'s are' if count != 1 else ' is'} already booked in this time off. "
            "They're listed under Time off, with a button to cancel them and email the students.")
