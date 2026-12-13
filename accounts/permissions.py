from django.contrib.auth.mixins import UserPassesTestMixin
from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from functools import wraps
from rest_framework.permissions import BasePermission


class IsTutor(BasePermission):
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_tutor)


class TutorRequiredMixin(UserPassesTestMixin):
    def test_func(self):
        return self.request.user.is_authenticated and self.request.user.is_tutor


def tutor_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not (request.user.is_authenticated and request.user.is_tutor):
            raise PermissionDenied
        return view(request, *args, **kwargs)

    return wrapper


LESSONS_ONLY = "Lessons and lesson notes come with a tutor. Book a free trial to get started."


def not_for_learners(view):
    """Pages for tutored students only (lessons, notes). Learners are sent to the free trial page."""
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if request.user.is_authenticated and request.user.is_learner:
            messages.info(request, LESSONS_ONLY)
            return redirect("trial_book")
        return view(request, *args, **kwargs)

    return wrapper
