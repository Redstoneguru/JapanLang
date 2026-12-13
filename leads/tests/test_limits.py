from django.test import RequestFactory

from leads.limits import RateLimit


def from_ip(ip: str):
    return RequestFactory().get("/", REMOTE_ADDR=ip)


def test_allows_up_to_the_limit_then_refuses():
    limit = RateLimit("test-limit", per_hour=2)
    assert [limit.allows(from_ip("1.1.1.1")) for _ in range(3)] == [True, True, False]


def test_each_visitor_has_their_own_count():
    limit = RateLimit("test-limit", per_hour=1)
    assert limit.allows(from_ip("1.1.1.1")) and limit.allows(from_ip("2.2.2.2"))
