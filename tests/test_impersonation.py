import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import Client

from accounts.impersonation import SESSION_KEY, Impersonation
from flashcards.models import Deck, Review

User = get_user_model()
pytestmark = pytest.mark.django_db


@pytest.fixture
def tutor():
    return User.objects.create_user("sensei", password="pw-12345-x", role="tutor", display_name="Sensei")


@pytest.fixture
def student():
    return User.objects.create_user("testkid", password="pw-12345-x", role="student", display_name="Test Kid")


def client_for(user):
    c = Client()
    c.force_login(user)
    return c


def start(c, user):
    return c.post(f"/students/{user.pk}/impersonate/")


def current_user_id(c):
    return int(c.session["_auth_user_id"])


# ---------- starting ----------
def test_tutor_can_view_as_student(tutor, student):
    c = client_for(tutor)
    res = start(c, student)
    assert res.status_code == 302 and res.url == "/"
    assert current_user_id(c) == student.pk
    assert c.session[SESSION_KEY] == tutor.pk


def test_banner_shows_while_impersonating(tutor, student):
    c = client_for(tutor)
    start(c, student)
    page = c.get("/").content.decode()
    assert "Viewing as <b>Test Kid</b>" in page and "Switch back to Sensei" in page
    assert "Students</a>" not in page  # really sees the student's site


def test_no_banner_normally(tutor):
    assert "impersonation-bar" not in client_for(tutor).get("/").content.decode()


def test_student_page_has_view_as_button(tutor, student):
    page = client_for(tutor).get(f"/students/{student.pk}/").content.decode()
    assert f"/students/{student.pk}/impersonate/" in page and "View as student" in page


def test_actions_are_saved_to_the_student(tutor, student):
    call_command("seed_decks", stdout=open("/dev/null", "w"))
    c = client_for(tutor)
    start(c, student)
    card = Deck.objects.get(title="Hiragana").cards.first()
    c.post("/api/reviews/", {"card": card.id, "rating": 3}, content_type="application/json")
    assert Review.objects.get().student == student


# ---------- who can be impersonated ----------
def test_students_cannot_impersonate(student):
    other = User.objects.create_user("other", password="pw-12345-x", role="student")
    c = client_for(student)
    assert start(c, other).status_code == 403
    assert current_user_id(c) == student.pk


def test_cannot_impersonate_tutor_staff_or_inactive(tutor):
    other_tutor = User.objects.create_user("t2", password="pw-12345-x", role="tutor")
    staff = User.objects.create_user("staffer", password="pw-12345-x", role="student", is_staff=True)
    inactive = User.objects.create_user("gone", password="pw-12345-x", role="student", is_active=False)
    c = client_for(tutor)
    assert start(c, other_tutor).status_code == 404
    assert start(c, staff).status_code == 403
    assert start(c, inactive).status_code == 403
    assert current_user_id(c) == tutor.pk


def test_get_is_not_allowed(tutor, student):
    c = client_for(tutor)
    assert c.get(f"/students/{student.pk}/impersonate/").status_code == 405
    assert current_user_id(c) == tutor.pk


def test_can_start_rules(tutor, student):
    assert Impersonation.can_start(tutor, student)
    assert not Impersonation.can_start(student, tutor)
    assert not Impersonation.can_start(tutor, tutor)


# ---------- switching back ----------
def test_switch_back_restores_tutor(tutor, student):
    c = client_for(tutor)
    start(c, student)
    res = c.post("/impersonate/stop/")
    assert res.status_code == 302 and res.url == f"/students/{student.pk}/"
    assert current_user_id(c) == tutor.pk
    assert SESSION_KEY not in c.session
    assert "impersonation-bar" not in c.get("/").content.decode()


def test_stop_without_impersonating_changes_nothing(student):
    c = client_for(student)
    assert c.post("/impersonate/stop/").url == "/"
    assert current_user_id(c) == student.pk


def test_stop_logs_out_if_tutor_lost_access(tutor, student):
    c = client_for(tutor)
    start(c, student)
    tutor.role = User.Role.STUDENT
    tutor.save()
    assert c.post("/impersonate/stop/").url == "/login/"
    assert "_auth_user_id" not in c.session


def test_logout_ends_impersonation(tutor, student):
    c = client_for(tutor)
    start(c, student)
    c.post("/logout/")
    assert SESSION_KEY not in c.session and "_auth_user_id" not in c.session


# ---------- Django admin action ----------
def admin_client():
    admin_user = User.objects.create_superuser("boss", password="pw-12345-x")
    return client_for(admin_user), admin_user


def run_action(c, users):
    body = {"action": "impersonate", "_selected_action": [u.pk for u in users]}
    return c.post("/admin/accounts/user/", body)


def test_admin_action_signs_in_as_student(student):
    c, admin_user = admin_client()
    res = run_action(c, [student])
    assert res.status_code == 302 and res.url == "/"
    assert current_user_id(c) == student.pk and c.session[SESSION_KEY] == admin_user.pk


def test_admin_action_needs_exactly_one_student(tutor, student):
    c, admin_user = admin_client()
    run_action(c, [student, tutor])
    assert current_user_id(c) == admin_user.pk
    run_action(c, [tutor])
    assert current_user_id(c) == admin_user.pk
