"""The previews of account and free-guide emails: built from made-up people, nothing saved."""

import pytest

from accounts.models import User
from leads.models import Lead
from scheduling.account_previews import account_previews, signup_previews

pytestmark = pytest.mark.django_db


def subjects(previews) -> list[str]:
    return [m.subject for p in previews for m in p.messages]


def test_accounts_group_has_the_signup_link_confirmation_reset_and_now_a_student():
    assert subjects(account_previews()) == ["Your next step: create your JapanLang account",
                                            "Please confirm your email address", "Reset your JapanLang password",
                                            "You're now a student: your lessons are in your account"]


def test_reset_preview_links_to_the_site(settings):
    settings.SITE_URL = "https://japanlang.com"
    body = account_previews()[2].messages[0].body
    assert "https://japanlang.com/password/reset/" in body and "Hi Aiko" in body


def test_signup_group_has_the_free_guide_and_welcome_emails():
    titles = subjects(signup_previews())
    assert titles[0].startswith("Your free guide: ") and titles[1] == "Welcome to JapanLang: your free flashcards are ready"


def test_previews_are_tagged_like_the_real_emails():
    tags = [m.tags for p in account_previews() + signup_previews() for m in p.messages]
    assert tags == [["signup-link"], ["confirm-email"], ["password-reset"], ["student-welcome"],
                    ["guide-confirm"], ["learner-welcome"]]


def test_building_previews_saves_nobody():
    account_previews() + signup_previews()
    assert not User.objects.exists() and not Lead.objects.exists()
