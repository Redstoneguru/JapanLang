"""Small lesson summaries for other pages (home screens, the tutor's student page)."""

from datetime import timedelta

from django.utils import timezone

from .models import Lesson, LessonSeries, Prospect


def next_lesson(student):
    return Lesson.objects.upcoming(timezone.now()).for_user(student).first()


def todays_lessons():
    start = timezone.localtime().replace(hour=0, minute=0, second=0, microsecond=0)
    lessons = Lesson.objects.scheduled().filter(start__gte=start, start__lt=start + timedelta(days=1))
    return lessons.select_related("student", "prospect")


def student_schedule(student) -> dict:
    return {
        "upcoming_lessons": Lesson.objects.upcoming(timezone.now()).for_user(student)[:5],
        "lesson_series": LessonSeries.objects.filter(student=student, active=True),
    }


def convert_prospect(prospect: Prospect, student) -> int:
    """Link a prospect to their new student account and move their lessons over."""
    prospect.student = student
    prospect.save(update_fields=["student"])
    return prospect.lessons.update(student=student)
