"""Wrong passwords are limited on the login page and /admin/."""

import pytest

from accounts.login_limits import FAILURES_ALLOWED, LOCKED, WRONG

pytestmark = pytest.mark.django_db


def login(client, username="sensei", password="wrong", url="/login/", ip="1.2.3.4"):
    return client.post(url, {"username": username, "password": password}, REMOTE_ADDR=ip)


def test_wrong_password_says_email_or_username(client, tutor):
    assert WRONG in login(client).content.decode().replace("&#x27;", "'")


def test_locked_after_too_many_wrong_passwords(client, tutor):
    for _ in range(FAILURES_ALLOWED):
        login(client)
    response = login(client, password="pw")  # even the right password is refused while locked
    assert response.status_code == 200 and "Too many wrong passwords" in response.content.decode()


def test_lock_follows_the_account_across_connections(client, tutor):
    for n in range(FAILURES_ALLOWED):
        login(client, ip=f"10.0.0.{n}")
    assert "Too many wrong passwords" in login(client, ip="9.9.9.9").content.decode()


def test_right_password_logs_in_and_clears_the_count(client, tutor):
    for _ in range(FAILURES_ALLOWED - 1):
        login(client)
    assert login(client, password="pw").status_code == 302
    client.logout()
    assert login(client, ip="5.5.5.5").status_code == 200  # counting starts again for the account


def test_admin_login_is_limited_too(client, tutor):
    tutor.is_staff = True
    tutor.save()
    for _ in range(FAILURES_ALLOWED):
        login(client, url="/admin/login/")
    assert "Too many wrong passwords" in login(client, password="pw", url="/admin/login/").content.decode()
