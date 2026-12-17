"""Someone who books a second free trial stays one prospect. What they told the tutor first
brought them (heard_from) keeps the first answer; a name that only repeats the start of the
earlier one (the account's first name, filled in when booking logged in) doesn't replace it.
Everything else, utm_* tags included (the funnel's nudge table), takes the newest booking's."""

from datetime import timedelta

import pytest
from django.utils import timezone

from scheduling.models import Lesson, Prospect
from scheduling.prospects import _fuller_name, merge_with_earlier

pytestmark = pytest.mark.django_db


def booked(status=Lesson.Status.SCHEDULED, **details) -> Prospect:
    prospect = Prospect.objects.create(email="hana@example.com", **details)
    start = timezone.now() + timedelta(days=3)
    Lesson.objects.create(start=start, end=start + timedelta(minutes=15), kind=Lesson.Kind.TRIAL,
                          status=status, prospect=prospect)
    return prospect


def merged(first: dict, second: dict) -> Prospect:
    booked(status=Lesson.Status.CANCELLED, **first)
    return merge_with_earlier(booked(**second))


def test_booking_again_logged_in_keeps_the_full_name_and_first_answer():
    survivor = merged({"name": "Hana Test", "heard_from": "TikTok"}, {"name": "Hana", "heard_from": "Flashcard app"})
    assert (survivor.name, survivor.heard_from) == ("Hana Test", "TikTok")


def test_the_newest_answers_and_tags_win():
    first = {"name": "Hana", "level": "none", "time_zone": "Europe/Paris", "utm_source": "tiktok"}
    second = {"name": "Hana", "level": "kana", "time_zone": "Asia/Tokyo", "utm_source": "app", "utm_campaign": "home"}
    survivor = merged(first, second)
    assert (survivor.level, survivor.time_zone) == ("kana", "Asia/Tokyo")
    assert (survivor.utm_source, survivor.utm_campaign) == ("app", "home")


def test_a_source_the_first_booking_lacked_is_filled_in():
    assert merged({"name": "Hana"}, {"name": "Hana", "heard_from": "A friend"}).heard_from == "A friend"


def test_one_prospect_remains_with_both_trials():
    survivor = merged({"name": "Hana Test"}, {"name": "Hana"})
    assert Prospect.objects.count() == 1 and survivor.lessons.count() == 2


@pytest.mark.parametrize("earlier, newer, kept", [
    ("Hana Tanaka", "Hana", "Hana Tanaka"),  # only the first name again
    ("hana tanaka", " HANA ", "hana tanaka"),  # case and spaces don't matter
    ("Mia", "Mia T", "Mia T"),  # a fuller name replaces it
    ("Mia", "Sam", "Sam"),  # a different name replaces it
    ("Mia", "", "Mia"),
    ("", "Mia", "Mia"),
])
def test_fuller_name(earlier, newer, kept):
    assert _fuller_name(earlier, newer) == kept
