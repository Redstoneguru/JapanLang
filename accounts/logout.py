"""Logging out: Django's own logout, plus forgetting the free trial this browser remembers
(scheduling/remembered_trial.py), so the next person on a shared computer starts clean."""

from django.contrib.auth.views import LogoutView

from scheduling.remembered_trial import forget_trial


class ForgetfulLogoutView(LogoutView):
    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        forget_trial(response)
        return response
