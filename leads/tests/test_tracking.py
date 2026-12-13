from django.test import RequestFactory

from leads.tracking import remember_utm, utm_for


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
