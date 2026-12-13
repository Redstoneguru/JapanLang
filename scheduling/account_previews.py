"""Previews of the emails that aren't about lessons: accounts and free guides.

Built from unsaved, made-up people with the same code that sends the real emails.
"""

from urllib.parse import urlsplit

from django.conf import settings

from accounts.invites import invite_email
from accounts.learners import welcome_email
from accounts.models import User
from accounts.password_reset import reset_email
from leads.emails import confirmation_email
from leads.guides import GUIDES
from leads.models import Lead

from .feed import site_url
from .preview import Preview


def account_previews() -> list[Preview]:
    return [invite_preview(), reset_preview()]


def signup_previews() -> list[Preview]:
    return [guide_preview(), welcome_preview()]


def invite_preview() -> Preview:
    student = User(username="mia", email="mia@example.com")
    msg = invite_email(student, link=site_url("/welcome/…/…/"))
    return Preview("Invitation", "When you create a student account with \"Email them an invitation\" ticked.", [msg])


def reset_preview() -> Preview:
    student = User(username="aiko", display_name="Aiko", email="aiko@example.com")
    site = urlsplit(settings.SITE_URL)
    context = {"user": student, "protocol": site.scheme, "domain": site.netloc, "uid": "…", "token": "…"}
    return Preview("Password reset", "When someone uses \"Forgot your password?\" on the login page.",
                   [reset_email(context, student.email)])


def guide_preview() -> Preview:
    guide = GUIDES[0]
    lead = Lead(email="mia@example.com", first_name="Mia", guide=guide.slug)
    return Preview("Free guide", "When someone asks for a free PDF guide. The link confirms their address.",
                   [confirmation_email(lead, guide)])


def welcome_preview() -> Preview:
    learner = User(username="mia", first_name="Mia", email="mia@example.com", role=User.Role.LEARNER)
    lead = Lead(email=learner.email, first_name="Mia", guide=Lead.APP_SIGNUP)
    return Preview("Welcome (free flashcards)", "When someone signs up for free flashcards on the Start page.",
                   [welcome_email(learner, lead)])
