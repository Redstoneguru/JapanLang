"""Turn a guide into one HTML document, using Django's template engine on its own."""

from pathlib import Path

import django
from django.conf import settings
from django.template import Context, Engine

TEMPLATES = Path(__file__).resolve().parent.parent / "templates"


def engine() -> Engine:
    if not settings.configured:
        settings.configure()
        django.setup()
    return Engine(dirs=[str(TEMPLATES)], autoescape=True)


def render(guide) -> str:
    return engine().get_template(guide.template).render(Context(guide.context()))
