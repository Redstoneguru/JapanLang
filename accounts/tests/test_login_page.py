"""The login page wording: everyone logs in with their email now."""


def test_login_page_asks_for_email_only(client, db):
    html = client.get("/login/").content.decode()
    assert "Log in with your email." in html and "username your tutor gave you" not in html
