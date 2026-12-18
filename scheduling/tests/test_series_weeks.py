"""Weekly lessons: each week is made once, even after it is moved, and never twice when two
requests extend a series at the same moment (F1, F7). Clock: Monday 1 March 2027, 09:00 LA."""

from datetime import date, datetime, time, timedelta
from importlib import import_module
from unittest.mock import patch
from zoneinfo import ZoneInfo

import pytest
from django.apps import apps
from django.contrib.auth import get_user_model

from scheduling.booking import BookingService
from scheduling.models import BookingSettings, Lesson, LessonSeries
from scheduling.series import SeriesExtender

User = get_user_model()
pytestmark = pytest.mark.django_db
LA = ZoneInfo("America/Los_Angeles")
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=LA)
migration = import_module("scheduling.migrations.0007_lesson_occurrence")


@pytest.fixture(autouse=True)
def fixed_clock(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    BookingSettings.objects.update_or_create(pk=1, defaults={"time_zone": "America/Los_Angeles"})
    with patch("django.utils.timezone.now", return_value=NOW):
        yield


@pytest.fixture
def series():
    kai = User.objects.create_user("kai", email="kai@example.com", password="pw", role=User.Role.STUDENT)
    return LessonSeries.objects.create(student=kai, weekday=1, start_time=time(17), starts_on=date(2027, 3, 1))


def extend(series):
    return SeriesExtender(BookingSettings.load(), NOW).extend(series)


def test_each_lesson_knows_its_week(series):
    extend(series)
    first = series.lessons.order_by("start").first()
    assert first.occurrence == date(2027, 3, 2)


def test_a_moved_lesson_is_not_made_again(series):
    extend(series)
    lesson = series.lessons.get(occurrence=date(2027, 3, 9))
    BookingService(NOW).tutor_move(lesson, datetime(2027, 3, 10, 12, tzinfo=LA))
    assert extend(series) == 0
    assert series.lessons.filter(occurrence=date(2027, 3, 9)).count() == 1


def test_a_cancelled_week_is_not_made_again(series):
    extend(series)
    series.lessons.filter(occurrence=date(2027, 3, 9)).update(status=Lesson.Status.CANCELLED)
    assert extend(series) == 0


def test_a_second_copy_of_a_week_is_refused(series):
    """What happens when another request made the week a moment earlier."""
    extender = SeriesExtender(BookingSettings.load(), NOW)
    assert extender._create(series, date(2027, 3, 9)) == 1
    Lesson.objects.filter(series=series).update(start=datetime(2027, 3, 9, 8, tzinfo=LA),
                                                end=datetime(2027, 3, 9, 9, tzinfo=LA))
    assert extender._create(series, date(2027, 3, 9)) == 0
    assert series.lessons.count() == 1


def test_steady_extension_is_one_query_per_series(series, django_assert_max_num_queries):
    extender = SeriesExtender(BookingSettings.load(), NOW)
    extender.extend(series)
    with django_assert_max_num_queries(1):
        extender.extend(series)


def old_lesson(series, start, **extra):
    return Lesson.objects.create(start=start, end=start + timedelta(hours=1), student=series.student,
                                 series=series, **extra)


def test_migration_dates_existing_lessons_and_leaves_duplicates_undated(series):
    first = old_lesson(series, datetime(2027, 3, 2, 17, tzinfo=LA))
    copy = old_lesson(series, datetime(2027, 3, 2, 17, tzinfo=LA))
    migration.fill_occurrences(apps, None)
    first.refresh_from_db()
    copy.refresh_from_db()
    assert (first.occurrence, copy.occurrence) == (date(2027, 3, 2), None)


def test_migration_uses_the_series_zone(series):
    late = old_lesson(series, datetime(2027, 3, 2, 23, tzinfo=LA))  # 3 March in UTC
    migration.fill_occurrences(apps, None)
    late.refresh_from_db()
    assert late.occurrence == date(2027, 3, 2)
