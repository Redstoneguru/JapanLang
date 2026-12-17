"""An email address this browser has proved it owns, by opening a link sent to it.

Set when someone confirms a free trial from the link in their inbox. If they then sign up
in the same browser with that address, the account starts confirmed: no second
"confirm your email" email. Kept in their session only, so it counts only for the browser
that actually clicked the link. A browser that merely booked the trial (maybe with
someone else's address) never gets it.
"""

from scheduling.email_keys import reaches_same_inbox

SESSION_KEY = "proved_email"


class ProvedEmail:
    def __init__(self, request):
        self.session = request.session

    def remember(self, email: str) -> None:
        if email:
            self.session[SESSION_KEY] = _normal(email)

    def proves(self, email: str) -> bool:
        return reaches_same_inbox(self.session.get(SESSION_KEY, ""), email)


def _normal(email: str) -> str:
    return email.strip().lower()
