"""Learners: people who signed up themselves for the free flashcards.

Signing up makes an account (role LEARNER), logs them in, records them as a lead
(with their marketing choice and which post sent them) and emails a welcome with a
link to confirm their address. Becoming a student later keeps the same account.
"""

import logging

from django.conf import settings
from django.contrib.auth import login
from django.core.mail import EmailMessage
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse

from config.mail import tagged
from leads.confirm import confirm_url
from leads.models import FunnelCount, Lead
from leads.tracking import utm_for
from scheduling.emails import reply_to_addresses, tutor_name
from scheduling.feed import site_url
from scheduling.models import Prospect
from scheduling.prospects import convert_prospect

from .deck_choice import DeckChoice
from .models import User
from .usernames import suggest_username

logger = logging.getLogger(__name__)
BACKEND = "accounts.backends.EmailOrUsernameBackend"
WELCOME_TAG = "learner-welcome"


def create_learner(first_name: str, email: str, password: str) -> User:
    username = suggest_username(first_name, email) or suggest_username("learner")
    user = User(username=username, email=email.strip().lower(), first_name=first_name, display_name=first_name)
    user.role = User.Role.LEARNER
    user.set_password(password)
    with transaction.atomic():  # the unique-email rule can refuse it if two sign-ups race
        user.save()  # the flashcards signal adds the default deck (Hiragana)
    return user


def sign_up(request, data: dict) -> User:
    """Creates the learner with the decks they picked on /start/ (or the default deck), logs
    them in, records the lead and sends the welcome email."""
    user = create_learner(data["first_name"], data["email"], data["password"])
    utm = utm_for(request)  # read the session before login, which clears it if an old login is in it
    _start_with_picked_decks(request, user)  # also before login, so the login signal finds no picks
    login(request, user, backend=BACKEND)
    lead = Lead.record(user.email, Lead.APP_SIGNUP, user.first_name, data["marketing_consent"], utm)
    send_welcome(user, lead)
    return user


def _start_with_picked_decks(request, user: User) -> None:
    choice = DeckChoice(request)
    if choice.exists():
        choice.start_new_account(user)
        FunnelCount.add(FunnelCount.Event.SIGNED_UP_WITH_PICKS)


def welcome_email(user: User, lead: Lead) -> EmailMessage:
    context = {"user": user, "confirm_url": confirm_url(lead), "login_url": site_url(reverse("login")),
               "tutor_name": tutor_name()}
    body = render_to_string("accounts/emails/learner_welcome.txt", context)
    msg = EmailMessage("Welcome! Your free flashcards are ready", body, settings.DEFAULT_FROM_EMAIL,
                       [user.email], reply_to=reply_to_addresses())
    return tagged(msg, WELCOME_TAG)


def send_welcome(user: User, lead: Lead) -> None:
    try:
        welcome_email(user, lead).send()
    except Exception:  # the account works anyway; the error is in the log
        logger.exception("Couldn't send the welcome email to learner %s", user.pk)


def learner_with_email(email: str) -> User | None:
    return User.objects.filter(role=User.Role.LEARNER, email__iexact=email).first() if email else None


def make_student(learner: User) -> None:
    """The tutor takes them on: same account and study history, now with lessons and notes.
    Any trial bookings with their email are linked to the account."""
    learner.role = User.Role.STUDENT
    learner.save(update_fields=["role"])
    prospect = Prospect.objects.filter(email__iexact=learner.email, student__isnull=True).first()
    if prospect:
        convert_prospect(prospect, learner)
