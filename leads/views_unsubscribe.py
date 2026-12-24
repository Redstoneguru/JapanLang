"""The unsubscribe page behind every follow-up email's footer link.

Opening the link only asks (link checkers and previews open links without anyone clicking);
the button unsubscribes. The same address also takes the one-click POST that email apps
send from their own Unsubscribe button (RFC 8058), which carries no CSRF token.
"""

from django.http import Http404
from django.shortcuts import render
from django.views.decorators.csrf import csrf_exempt

from .unsubscribe import email_for_code, is_subscribed, unsubscribe


@csrf_exempt
def unsubscribe_page(request, code):
    email = email_for_code(code)
    if email is None:
        raise Http404("No such link")
    if request.method == "POST":
        unsubscribe(email)
    context = {"email": email, "subscribed": is_subscribed(email)}
    return render(request, "leads/unsubscribe.html", context)
