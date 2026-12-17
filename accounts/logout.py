"""Logging out: Django's own logout, plus forgetting the free trial and free guide this browser
remembers (scheduling/remembered_trial.py, leads/remembered_lead.py), so the next person on a
shared computer starts clean."""

from django.contrib.auth.views import LogoutView

from leads.remembered_lead import forget_lead
from scheduling.remembered_trial import forget_trial


class ForgetfulLogoutView(LogoutView):
    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        forget_trial(response)
        forget_lead(response)
        return response
