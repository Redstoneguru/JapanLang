"""Lessons already booked inside a block of time off: the tutor is warned when adding it,
and can cancel them all in one go, emailing each student or prospect."""

from django.utils import dateformat, timezone

from .booking import BookingService
from .group_cancellation import GroupCancellationMailer
from .models import Lesson, TimeOff
from .series import weeks_not_yet_made


def clashing_lessons(block: TimeOff):
    return Lesson.objects.scheduled().overlapping(block.start, block.end).filter(start__gt=timezone.now()).order_by("start")


def with_clashes(blocks) -> list[tuple[TimeOff, list[Lesson]]]:
    """Each upcoming block with the lessons booked inside it, for the settings page."""
    return [(block, list(clashing_lessons(block).select_related("student", "prospect"))) for block in blocks]


def cancel_clashes(block: TimeOff) -> int:
    """Cancel every lesson booked inside the time off and email each person once, listing
    their dates. Returns how many lessons."""
    lessons = list(clashing_lessons(block).select_related("student", "prospect"))
    for lesson in lessons:
        BookingService().cancel(lesson, by_tutor=True)
    GroupCancellationMailer(lessons).send()
    return len(lessons)


def short_day(moment) -> str:
    """"Tue 13 Apr" on the tutor's clock."""
    return dateformat.format(timezone.localtime(moment), "D j M")


def clash_warning(block: TimeOff) -> str:
    return " ".join(filter(None, [_booked_warning(block), _weekly_warning(block)]))


def _booked_warning(block: TimeOff) -> str:
    count = clashing_lessons(block).count()
    if not count:
        return ""
    return (f"{count} lesson{'s are' if count != 1 else ' is'} already booked in this time off. "
            "They're listed under Time off, with a button to cancel them and email the students.")


def _weekly_warning(block: TimeOff) -> str:
    """Weekly lessons too far ahead to exist yet: they'll simply never be created, so the tutor
    should tell the student."""
    weeks = weeks_not_yet_made(block.start, block.end, timezone.now())
    if not weeks:
        return ""
    listed = ", ".join(f"{series.student.name} on {short_day(at)}" for series, at in weeks)
    return f"These weekly lessons fall in this time off and won't be added, so let the students know: {listed}."
