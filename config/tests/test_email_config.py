"""Building the MAILERS setting from the environment: Postmark, SMTP or the log."""

from config.email_config import (BROADCAST, CONSOLE_BACKEND, NO_TRACKING, POSTMARK_BACKEND, SMTP_BACKEND, anymail_settings,
                                 email_is_set_up, mailers, webhook_secret)

TOKEN = {"POSTMARK_SERVER_TOKEN": "server-token"}
SMTP = {"EMAIL_HOST": "smtp.example.com"}


def default(env) -> dict:
    return mailers(env)["default"]


def test_nothing_set_prints_to_the_log():
    assert mailers({}) == {"default": {"BACKEND": CONSOLE_BACKEND}, BROADCAST: {"BACKEND": CONSOLE_BACKEND}}


def test_an_empty_token_counts_as_unset():
    assert default({"POSTMARK_SERVER_TOKEN": ""}) == {"BACKEND": CONSOLE_BACKEND}


def test_postmark_token_wins_over_smtp():
    chosen = default({**TOKEN, **SMTP})
    assert chosen["BACKEND"] == POSTMARK_BACKEND and chosen["OPTIONS"]["server_token"] == "server-token"


def test_postmark_never_tracks_opens_or_links():
    assert default(TOKEN)["OPTIONS"]["send_defaults"] == NO_TRACKING


def test_stream_is_used_only_when_named():
    assert "message_stream" not in default(TOKEN)["OPTIONS"]
    named = default({**TOKEN, "POSTMARK_MESSAGE_STREAM": "japanlang-transactional"})
    assert named["OPTIONS"]["message_stream"] == "japanlang-transactional"


def test_smtp_defaults_to_port_587_with_tls():
    chosen = default(SMTP)
    assert chosen["BACKEND"] == SMTP_BACKEND
    assert chosen["OPTIONS"] == {"host": "smtp.example.com", "port": 587, "username": "", "password": "",
                                 "use_tls": True}


def test_smtp_reads_port_login_and_tls_choice():
    env = {**SMTP, "EMAIL_PORT": "2525", "EMAIL_HOST_USER": "me", "EMAIL_HOST_PASSWORD": "pw", "EMAIL_USE_TLS": "false"}
    options = default(env)["OPTIONS"]
    assert (options["port"], options["username"], options["password"], options["use_tls"]) == (2525, "me", "pw", False)


def test_webhook_secret_needs_both_user_and_password():
    assert webhook_secret({"POSTMARK_WEBHOOK_USER": "pm"}) is None
    both = {"POSTMARK_WEBHOOK_USER": "pm", "POSTMARK_WEBHOOK_PASSWORD": "s3cret"}
    assert webhook_secret(both) == "pm:s3cret" and anymail_settings(both) == {"WEBHOOK_SECRET": "pm:s3cret"}


def test_no_webhook_secret_leaves_anymail_empty():
    assert anymail_settings(TOKEN) == {}


def test_email_is_set_up_only_when_not_printing_to_the_log(settings):
    settings.MAILERS = mailers({})
    assert not email_is_set_up()
    settings.MAILERS = mailers(TOKEN)
    assert email_is_set_up()


def test_a_local_server_prints_to_the_log_even_with_a_token():
    chosen = mailers({**TOKEN, **SMTP}, local=True)
    assert chosen == {"default": {"BACKEND": CONSOLE_BACKEND}, BROADCAST: {"BACKEND": CONSOLE_BACKEND}}


def test_a_local_server_sends_for_real_when_asked():
    assert default_local({**TOKEN, "SEND_REAL_EMAIL": "true"})["BACKEND"] == POSTMARK_BACKEND


def test_send_real_email_does_nothing_without_a_mailer():
    assert default_local({"SEND_REAL_EMAIL": "true"}) == {"BACKEND": CONSOLE_BACKEND}


def default_local(env) -> dict:
    return mailers(env, local=True)["default"]


# ---------- the broadcast mailer (follow-up emails) ----------
def test_broadcast_uses_postmarks_broadcast_stream_by_default():
    assert mailers(TOKEN)[BROADCAST]["OPTIONS"]["message_stream"] == "broadcast"


def test_broadcast_stream_can_be_named():
    env = {**TOKEN, "POSTMARK_MESSAGE_STREAM": "japanlang-transactional", "POSTMARK_BROADCAST_STREAM": "news"}
    chosen = mailers(env)
    assert chosen[BROADCAST]["OPTIONS"]["message_stream"] == "news"
    assert chosen["default"]["OPTIONS"]["message_stream"] == "japanlang-transactional"


def test_broadcast_never_tracks_opens_or_links():
    assert mailers(TOKEN)[BROADCAST]["OPTIONS"]["send_defaults"] == NO_TRACKING


def test_broadcast_without_postmark_matches_the_default():
    assert mailers(SMTP)[BROADCAST] == mailers(SMTP)["default"]
