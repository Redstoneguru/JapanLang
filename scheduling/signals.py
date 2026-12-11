from django.contrib.auth.signals import user_logged_in
from django.dispatch import receiver

from .zones import remember_zone


@receiver(user_logged_in)
def save_student_zone(sender, request, user, **kwargs):
    """The login page sends the browser's time zone along with the password."""
    if request is not None and user.is_student:
        remember_zone(user, request.POST.get("time_zone"))
