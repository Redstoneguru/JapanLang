"""The header's ☰ menu: phones get one button instead of a wrapping row of links."""

import pytest
from django.test import Client

from accounts.models import User

pytestmark = pytest.mark.django_db


def page_for(user=None) -> str:
    client = Client()
    if user:
        client.force_login(user)
    return client.get("/").content.decode()


def test_signed_in_header_has_the_menu_button_and_panel():
    page = page_for(User.objects.create_user("kai", email="kai@example.com", password="pw"))
    assert 'data-nav-toggle aria-controls="nav-panel" aria-expanded="false"' in page
    assert page.index('id="nav-panel"') < page.index('class="nav"') < page.index("Log out")
    assert "js/nav_menu.js" in page


def test_visitors_keep_their_simple_header():
    page = page_for()
    assert "data-nav-toggle" not in page and "js/nav_menu.js" not in page
