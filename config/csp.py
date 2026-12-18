"""The Content-Security-Policy: which scripts, styles and connections a page may use.

Scripts run only from this site, Cloudflare's bot check (when it's on), or inline blocks
carrying the request's nonce (`<script nonce="{{ csp_nonce }}">`). Inline event handlers
(onclick=...) are refused, so page behaviour lives in static/js (page_helpers.js).
Inline styles stay allowed: the templates and the calendar use style attributes, and a
style can't run code.
"""

from django.utils.csp import CSP

TURNSTILE = "https://challenges.cloudflare.com"
GOOGLE_FONTS_CSS = "https://fonts.googleapis.com"
GOOGLE_FONTS_FILES = "https://fonts.gstatic.com"


def content_security_policy() -> dict:
    """The policy for SECURE_CSP (django.middleware.csp.ContentSecurityPolicyMiddleware)."""
    return {
        "default-src": [CSP.SELF],
        "script-src": [CSP.SELF, CSP.NONCE, TURNSTILE],
        "style-src": [CSP.SELF, CSP.UNSAFE_INLINE, GOOGLE_FONTS_CSS],
        "font-src": [CSP.SELF, GOOGLE_FONTS_FILES],
        "img-src": [CSP.SELF, "data:"],
        "connect-src": [CSP.SELF],  # the API, and the live documents' WebSocket on this host
        "frame-src": [CSP.SELF, TURNSTILE],
        "frame-ancestors": [CSP.NONE],
        "object-src": [CSP.NONE],
        "base-uri": [CSP.SELF],
        "form-action": [CSP.SELF],
    }
