"""Error alerts by email: a crashed page, a failed email or a failing scheduled job reaches you the same day.

Django's own error emails (mail_admins), sent through the site's normal mailer (Postmark).
They go to ERROR_EMAIL, or to REPLY_TO_EMAIL when that isn't set, and only when DEBUG is off.
The same error is emailed at most once an hour, so a job failing every 15 minutes
can't use up the month's Postmark allowance.
"""

import hashlib
import logging
from collections.abc import Mapping

from django.core.cache import cache

THROTTLE_SECONDS = 60 * 60


def alert_address(env: Mapping[str, str]) -> str:
    return env.get("ERROR_EMAIL") or env.get("REPLY_TO_EMAIL") or ""


def admins(env: Mapping[str, str]) -> list[str]:
    """The ADMINS setting: who gets error emails (empty: nobody)."""
    address = alert_address(env)
    return [address] if address else []


class OncePerHour(logging.Filter):
    """Lets each distinct error through once per THROTTLE_SECONDS (by logger, place and message)."""

    def filter(self, record: logging.LogRecord) -> bool:
        place = f"{record.name}:{record.pathname}:{record.lineno}:{record.msg}"
        key = "error-alert:" + hashlib.sha256(place.encode()).hexdigest()
        try:
            return cache.add(key, 1, THROTTLE_SECONDS)
        except Exception:  # a broken cache must not hide the error
            return True


def logging_config(alerts_on: bool) -> dict:
    """The LOGGING setting: everything to the console, and errors by email when alerts_on."""
    handlers = ["console", "mail_admins"] if alerts_on else ["console"]
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {"once_per_hour": {"()": "config.error_alerts.OncePerHour"}},
        "handlers": {
            "console": {"class": "logging.StreamHandler"},
            "mail_admins": {"class": "django.utils.log.AdminEmailHandler", "level": "ERROR",
                            "filters": ["once_per_hour"]},
        },
        "root": {"handlers": handlers, "level": "INFO"},
        # Django's own loggers pass everything up to root, so nothing is printed or emailed twice.
        "loggers": {"django": {"handlers": [], "level": "INFO", "propagate": True}},
    }
