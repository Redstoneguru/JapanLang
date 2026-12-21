"""A link straight to the inbox of the big email services, for the "check your email"
page. On a computer it opens the webmail (Gmail opens a search that includes spam, for the
confirmation email itself). On a phone the page tries the service's app first: `ios` is the
app's URL scheme, `android` a Chrome intent that falls back to the webmail if the app is missing."""

from dataclasses import dataclass
from urllib.parse import quote

GMAIL_SEARCH = 'in:anywhere subject:"confirm your free trial"'


@dataclass(frozen=True)
class MailService:
    name: str
    domains: tuple
    web: str
    ios: str | None = None  # the app's URL scheme on iPhone/iPad
    android: str | None = None  # the app's package on Android

    def android_intent(self) -> str | None:
        """Opens the app on Android; Chrome goes to the webmail if it isn't installed."""
        if not self.android:
            return None
        return (f"intent://#Intent;action=android.intent.action.MAIN;category=android.intent.category.LAUNCHER;"
                f"package={self.android};S.browser_fallback_url={quote(self.web, safe='')};end")

    def links(self) -> dict:
        return {"name": self.name, "url": self.web, "ios": self.ios, "android": self.android_intent()}


SERVICES = (
    MailService("Gmail", ("gmail.com", "googlemail.com"),
                "https://mail.google.com/mail/u/0/#search/" + quote(GMAIL_SEARCH), "googlegmail://", "com.google.android.gm"),
    MailService("Outlook", ("outlook.com", "hotmail.com", "live.com", "msn.com"),
                "https://outlook.live.com/mail/0/", "ms-outlook://", "com.microsoft.office.outlook"),
    MailService("Yahoo Mail", ("yahoo.com", "ymail.com"),
                "https://mail.yahoo.com/", "ymail://", "com.yahoo.mobile.client.android.mail"),
    MailService("iCloud Mail", ("icloud.com", "me.com", "mac.com"), "https://www.icloud.com/mail/", "message://"),
)


def inbox_for(email: str) -> dict | None:
    """{"name": "Gmail", "url": ..., "ios": ..., "android": ...} for a known service, else None."""
    domain = (email or "").rpartition("@")[2].strip().lower()
    service = next((s for s in SERVICES if domain in s.domains), None)
    return service.links() if service else None
