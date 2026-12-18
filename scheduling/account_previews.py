"""Previews of the emails that aren't about lessons: accounts and free guides.

Built from unsaved, made-up people with the same code that sends the real emails.
"""

from urllib.parse import urlsplit

from django.conf import settings

from accounts.email_confirmation import confirmation_email as account_confirmation_email
from accounts.learners import welcome_email
from accounts.models import User
from accounts.password_reset import reset_email
from accounts.signup_links import signup_link_email
from accounts.student_welcome import student_welcome_email
from leads.emails import confirmation_email
from leads.guides import GUIDES
from leads.models import Lead

from .feed import site_url
from .models import Prospect
from .preview import Preview


def account_previews() -> list[Preview]:
    return [signup_link_preview(), confirm_preview(), reset_preview(), student_welcome_preview()]


def signup_previews() -> list[Preview]:
    return [guide_preview(), welcome_preview()]


def signup_link_preview() -> Preview:
    prospect = Prospect(name="Mia Tanaka", email="mia@example.com")
    return Preview("Sign-up link", "When you press \"Email them a sign-up link\" on a trial's page. Once they sign "
                   "up and confirm their email, they become a student automatically.", [signup_link_email(prospect)])


def student_welcome_preview() -> Preview:
    learner = User(username="mia", first_name="Mia", display_name="Mia", email="mia@example.com")
    return Preview("Now a student", "When you press \"Make them a student\" on a learner's or a trial's page. "
                   "(Students who join through a sign-up link are told on screen instead.)",
                   [student_welcome_email(learner)])


def confirm_preview() -> Preview:
    learner = User(username="mia", display_name="Mia", email="mia@example.com")
    msg = account_confirmation_email(learner, link=site_url("/confirm-email/…/"))
    return Preview("Confirm email (sent again)", "When someone presses \"Resend it\" in the banner, you resend it "
                   "from their page, or you change their email.", [msg])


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
