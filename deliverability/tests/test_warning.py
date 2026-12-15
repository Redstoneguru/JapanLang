"""The warning on student and prospect pages."""

from datetime import datetime, timezone as dt_timezone

import pytest
from django.contrib.auth import get_user_model
from django.template import Context, Template

from deliverability.lookup import latest_problem
from deliverability.models import EmailProblem

pytestmark = pytest.mark.django_db
User = get_user_model()


def problem(email="kai@example.com", kind=EmailProblem.Kind.BOUNCED, day=14):
    return EmailProblem.objects.create(email=email, kind=kind, description="Mailbox not found",
                                       occurred_at=datetime(2026, 12, day, 12, tzinfo=dt_timezone.utc))


def render(email):
    return Template("{% load email_problems %}{% email_problem email %}").render(Context({"email": email}))


def test_latest_problem_ignores_case_and_picks_newest():
    problem(day=1)
    newest = problem(kind=EmailProblem.Kind.COMPLAINED, day=10)
    assert latest_problem("KAI@example.com") == newest


def test_no_problem_for_blank_or_clean_address():
    problem()
    assert latest_problem("") is None and latest_problem("mia@example.com") is None


def test_bounce_warning_text():
    problem()
    html = render("kai@example.com")
    assert "bounced on 14 Dec 2026" in html and "Mailbox not found" in html


def test_complaint_warning_text():
    problem(kind=EmailProblem.Kind.COMPLAINED)
    assert "marked an email from you as spam" in render("kai@example.com")


def test_nothing_rendered_without_a_problem():
    assert render("kai@example.com").strip() == ""


def test_student_page_shows_the_warning(client):
    tutor = User.objects.create_user("sensei", email="s@example.com", password="pw", role=User.Role.TUTOR)
    student = User.objects.create_user("kai", email="kai@example.com", password="pw", role=User.Role.STUDENT)
    problem()
    client.force_login(tutor)
    assert "bounced on 14 Dec 2026" in client.get(f"/students/{student.pk}/").content.decode()
