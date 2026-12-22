"""Every page loads the same fonts and stylesheet, and app.css only asks for serif weights that are loaded."""

import re
from pathlib import Path

import pytest
from django.template.loader import render_to_string
from django.test import Client

CSS = (Path(__file__).resolve().parent.parent / "static" / "css" / "app.css").read_text()
LOADED_SERIF = {"500", "600"}


def stylesheet_links(html: str) -> list[str]:
    return re.findall(r'href="([^"]*(?:app\.css|fonts\.googleapis\.com/css2)[^"]*)"', html)


def serif_rules() -> list[tuple[str, str]]:
    """(selector, body) for each CSS rule that sets the serif font."""
    return [(sel.strip(), body) for sel, body in re.findall(r"([^{}]+)\{([^{}]*)\}", CSS) if "var(--serif)" in body]


@pytest.mark.django_db
def test_home_login_and_error_pages_share_fonts_and_stylesheet():
    home = stylesheet_links(Client().get("/").content.decode())
    login = stylesheet_links(Client().get("/login/").content.decode())
    error = stylesheet_links(render_to_string("500.html"))
    assert len(home) == 2 and home == login == error


def test_serif_text_only_uses_loaded_weights():
    def weight(body):
        found = re.search(r"font-weight:\s*(\w+)", body)
        return found.group(1) if found else "unset"
    wrong = [f"{sel} ({weight(body)})" for sel, body in serif_rules() if weight(body) not in LOADED_SERIF]
    assert wrong == [], "say font-weight 500 or 600"


def test_the_loaded_serif_weights_match():
    links = render_to_string("_styles.html")
    assert "Noto+Serif+JP:wght@500;600&" in links
