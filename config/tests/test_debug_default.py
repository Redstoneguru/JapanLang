"""DEBUG is off unless the environment turns it on (a forgotten setting mustn't show tracebacks)."""

import subprocess
import sys

from django.conf import settings

SHOW_DEBUG = ("import django, os; os.environ['DJANGO_SETTINGS_MODULE'] = 'config.settings'; django.setup(); "
              "from django.conf import settings; print(settings.DEBUG)")


def debug_with(value: str) -> str:
    """Settings loaded fresh. The developer's .env never overrides a variable that's already set,
    so an empty DJANGO_DEBUG stands for a server that doesn't set it."""
    env = {"PATH": "", "DJANGO_SECRET_KEY": "x" * 50, "DJANGO_DEBUG": value}
    run = subprocess.run([sys.executable, "-c", SHOW_DEBUG], env=env, capture_output=True, text=True,
                         cwd=settings.BASE_DIR)
    return run.stdout.strip() or run.stderr[-500:]


def test_off_when_not_set():
    assert debug_with("") == "False"


def test_on_only_when_asked():
    assert debug_with("true") == "True"


def test_production_without_a_secret_key_refuses_to_start():
    run = subprocess.run([sys.executable, "-c", SHOW_DEBUG], env={"PATH": "", "DJANGO_DEBUG": "", "DJANGO_SECRET_KEY": ""},
                         capture_output=True, text=True, cwd=settings.BASE_DIR)
    assert "Set DJANGO_SECRET_KEY in production" in run.stderr
