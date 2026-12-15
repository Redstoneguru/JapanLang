import pytest
from django.contrib.auth.models import AnonymousUser
from django.test import RequestFactory

from leads.models import FunnelCount
from leads.tracking import booking_utm, count_visit, remember_utm, utm_for


def request_for(query: str, session=None):
    request = RequestFactory().get("/" + query)
    request.session = session if session is not None else {}
    return request


def test_utm_tags_are_kept_in_the_session():
    request = request_for("?utm_source=tiktok&utm_medium=social&utm_campaign=sfx&other=1")
    remember_utm(request)
    assert utm_for(request) == {"utm_source": "tiktok", "utm_medium": "social", "utm_campaign": "sfx"}


def test_the_first_visit_wins():
    session = {}
    remember_utm(request_for("?utm_source=tiktok", session))
    remember_utm(request_for("?utm_source=instagram", session))
    assert utm_for(request_for("", session)) == {"utm_source": "tiktok"}


def test_no_tags_means_nothing_is_stored():
    request = request_for("")
    remember_utm(request)
    assert utm_for(request) == {} and request.session == {}


def test_long_values_are_cut_short():
    request = request_for("?utm_campaign=" + "x" * 500)
    remember_utm(request)
    assert len(utm_for(request)["utm_campaign"]) == 100


def test_a_booking_link_with_tags_wins_over_the_first_visit():
    session = {"utm": {"utm_source": "tiktok"}}
    tags = booking_utm(request_for("?utm_source=app&utm_campaign=home", session))
    assert tags == {"utm_source": "app", "utm_medium": "", "utm_campaign": "home"}


def test_a_booking_link_without_tags_uses_the_first_visit():
    tags = booking_utm(request_for("", {"utm": {"utm_source": "tiktok"}}))
    assert tags == {"utm_source": "tiktok", "utm_medium": "", "utm_campaign": ""}


def visit(query: str, session: dict, user=None):
    request = request_for(query, session)
    request.user = user or AnonymousUser()
    count_visit(request)


@pytest.mark.django_db
def test_a_visit_is_counted_once_per_session_under_its_campaign():
    session = {}
    visit("?utm_source=tiktok&utm_campaign=sfx", session)
    visit("?utm_source=instagram", session)
    row = FunnelCount.objects.get()
    assert (row.event, row.utm_source, row.utm_campaign, row.count) == ("visit", "tiktok", "sfx", 1)
    assert utm_for(request_for("", session)) == {"utm_source": "tiktok", "utm_campaign": "sfx"}


@pytest.mark.django_db
def test_logged_in_people_arent_counted_as_visits(learner):
    visit("?utm_source=tiktok", {}, user=learner)
    assert not FunnelCount.objects.exists()
