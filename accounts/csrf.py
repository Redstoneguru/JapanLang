"""A friendlier page for a refused form (CSRF check failed).

This usually means the page was opened before someone logged in or out in another
tab, so its form still carries the old security token. Logging out gets a fresh
button; anything else is asked to reload and try again.
"""

from django.shortcuts import render
from django.urls import reverse


def csrf_failure(request, reason=""):
    context = {"logging_out": request.path == reverse("logout")}
    return render(request, "csrf_failure.html", context, status=403)
