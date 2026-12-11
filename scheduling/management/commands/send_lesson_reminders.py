"""Email a reminder about lessons starting in the next 24 hours (once per lesson).

Run it regularly from cron, e.g. every 15 minutes:
    docker compose -f docker-compose.prod.yml exec -T web python manage.py send_lesson_reminders
"""

from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from scheduling.emails import LessonMailer
from scheduling.models import Lesson

REMIND_WITHIN = timedelta(hours=24)


def due_reminders(now):
    return Lesson.objects.scheduled().filter(
        start__gt=now, start__lte=now + REMIND_WITHIN, reminder_sent_at__isnull=True
    ).select_related("student", "prospect")


class Command(BaseCommand):
    help = "Email reminders for lessons in the next 24 hours."

    def handle(self, *args, **options):
        now = timezone.now()
        lessons = list(due_reminders(now))
        for lesson in lessons:
            LessonMailer(lesson).send("reminder", notify_tutor=False)
        Lesson.objects.filter(pk__in=[lesson.pk for lesson in lessons]).update(reminder_sent_at=now)
        self.stdout.write(f"Sent {len(lessons)} reminder(s).")
