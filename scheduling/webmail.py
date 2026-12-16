"""A link straight to the inbox of the big webmail services, for the "check your email"
page. Gmail opens a search that includes spam, for the confirmation email itself."""

from urllib.parse import quote

GMAIL_SEARCH = 'in:anywhere subject:"confirm your free trial"'
_SERVICES = {
    "Gmail": (("gmail.com", "googlemail.com"), "https://mail.google.com/mail/u/0/#search/" + quote(GMAIL_SEARCH)),
    "Outlook": (("outlook.com", "hotmail.com", "live.com", "msn.com"), "https://outlook.live.com/mail/0/"),
    "Yahoo Mail": (("yahoo.com", "ymail.com"), "https://mail.yahoo.com/"),
    "iCloud Mail": (("icloud.com", "me.com", "mac.com"), "https://www.icloud.com/mail/"),
}


def inbox_for(email: str) -> dict | None:
    """{"name": "Gmail", "url": ...} for a known webmail address, else None."""
    domain = (email or "").rpartition("@")[2].strip().lower()
    for name, (domains, url) in _SERVICES.items():
        if domain in domains:
            return {"name": name, "url": url}
    return None
