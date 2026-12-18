"""The Content-Security-Policy (config/csp.py): on every page, with a nonce on inline scripts."""

import re
from pathlib import Path

import pytest
from django.conf import settings

from config.csp import TURNSTILE

pytestmark = pytest.mark.django_db
TEMPLATES = Path(settings.BASE_DIR) / "templates"


def policy(client, url="/login/") -> str:
    return client.get(url).headers["Content-Security-Policy"]


def test_pages_refuse_scripts_from_elsewhere_and_framing(client):
    csp = policy(client)
    assert "script-src 'self' 'nonce-" in csp and TURNSTILE in csp
    assert "frame-ancestors 'none'" in csp and "object-src 'none'" in csp and "'unsafe-inline'" not in csp.split("style-src")[0]


def test_inline_scripts_carry_this_responses_nonce(client):
    response = client.get("/login/")
    nonce = re.search(r"'nonce-([^']+)'", response.headers["Content-Security-Policy"]).group(1)
    assert f'<script nonce="{nonce}">' in response.content.decode()


def test_no_template_has_an_inline_script_without_a_nonce():
    for path in TEMPLATES.rglob("*.html"):
        for tag in re.findall(r"<script\b[^>]*>", path.read_text()):
            assert "src=" in tag or "nonce=" in tag, f"{path}: {tag}"


def test_no_template_uses_inline_event_handlers():
    for path in TEMPLATES.rglob("*.html"):
        assert not re.search(r"\son[a-z]+=\"", path.read_text()), path
