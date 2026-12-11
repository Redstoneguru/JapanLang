from django.utils import timezone

from .models import BookingSettings


class TutorTimezoneMiddleware:
    """Show and read times in the tutor's time zone (a booking setting) on every page."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        timezone.activate(BookingSettings.load().zone)
        try:
            return self.get_response(request)
        finally:
            timezone.deactivate()
