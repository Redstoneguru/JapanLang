"""Error alerts by email: who gets them, the logging setup, and the once-an-hour limit."""

import logging

import pytest
from django.core.cache import cache

from config.error_alerts import OncePerHour, admins, alert_address, logging_config


def test_error_email_wins_over_reply_to():
    assert alert_address({"ERROR_EMAIL": "ops@x.com", "REPLY_TO_EMAIL": "me@x.com"}) == "ops@x.com"


def test_falls_back_to_reply_to():
    assert admins({"REPLY_TO_EMAIL": "me@x.com"}) == ["me@x.com"]


def test_nobody_when_neither_is_set():
    assert admins({}) == []


def test_alerts_on_adds_the_email_handler():
    assert logging_config(True)["root"]["handlers"] == ["console", "mail_admins"]
    assert logging_config(False)["root"]["handlers"] == ["console"]


def test_django_logs_go_to_root_only_once():
    assert logging_config(True)["loggers"]["django"] == {"handlers": [], "level": "INFO", "propagate": True}


def record(msg="Job %s failed", line=10):
    return logging.LogRecord("scheduling.job_runner", logging.ERROR, "/app/x.py", line, msg, ("a",), None)


@pytest.fixture(autouse=True)
def empty_cache():
    cache.clear()
    yield
    cache.clear()


def test_same_error_passes_once():
    f = OncePerHour()
    assert f.filter(record()) and not f.filter(record())


def test_different_errors_each_pass():
    f = OncePerHour()
    assert f.filter(record(line=10)) and f.filter(record(line=11))


def test_broken_cache_lets_the_error_through(monkeypatch):
    def broken(*args, **kwargs):
        raise ConnectionError

    monkeypatch.setattr(cache, "add", broken)
    assert OncePerHour().filter(record())


def test_admin_email_is_sent_through_the_handler(settings, mailoutbox):
    from django.utils.log import AdminEmailHandler

    settings.ADMINS = ["me@x.com"]
    AdminEmailHandler().emit(record())
    assert mailoutbox[0].to == ["me@x.com"]
