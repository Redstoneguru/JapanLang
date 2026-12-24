"""How the site sends email: Django's MAILERS setting, built from environment variables.

The "default" mailer (lesson and account emails) is:
- Postmark (django-anymail) when POSTMARK_SERVER_TOKEN is set, on the stream
  named by POSTMARK_MESSAGE_STREAM (Postmark's default stream if unset);
- otherwise the SMTP server in EMAIL_HOST (with EMAIL_PORT, EMAIL_HOST_USER,
  EMAIL_HOST_PASSWORD, EMAIL_USE_TLS);
- otherwise the server log (local development).

The "broadcast" mailer (the follow-up emails after a free guide, leads/follow_up.py) is the
same, except that Postmark sends it on POSTMARK_BROADCAST_STREAM ("broadcast", Postmark's
usual name, if unset), so marketing email never affects the reputation of lesson emails.

A local server (DEBUG on) always prints to the log, even if a token or SMTP host is
around, unless SEND_REAL_EMAIL is true: testing on your laptop never emails real people.

Open and link tracking stay off: lesson emails carry private links (confirm,
change, cancel, set a password) that shouldn't be rewritten by a tracker.
"""

from collections.abc import Mapping

from django.conf import settings

POSTMARK_BACKEND = "anymail.backends.postmark.EmailBackend"
SMTP_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
CONSOLE_BACKEND = "config.mail.ReadableConsoleBackend"
NO_TRACKING = {"track_opens": False, "track_clicks": False}
TRUE_WORDS = {"1", "true", "yes", "on"}
BROADCAST = "broadcast"  # the mailer's name: send(using=BROADCAST)
DEFAULT_BROADCAST_STREAM = "broadcast"


def mailers(env: Mapping[str, str], local: bool = False) -> dict:
    """The MAILERS setting: a "default" and a "broadcast" mailer, chosen from the environment.
    `local` (DEBUG on) prints to the log unless SEND_REAL_EMAIL is true."""
    if local and env.get("SEND_REAL_EMAIL", "").lower() not in TRUE_WORDS:
        return {"default": {"BACKEND": CONSOLE_BACKEND}, BROADCAST: {"BACKEND": CONSOLE_BACKEND}}
    return {"default": default_mailer(env), BROADCAST: broadcast_mailer(env)}


def broadcast_mailer(env: Mapping[str, str]) -> dict:
    """The default mailer, on Postmark's Broadcast stream when sending through Postmark."""
    mailer = default_mailer(env)
    if mailer["BACKEND"] == POSTMARK_BACKEND:
        mailer["OPTIONS"]["message_stream"] = env.get("POSTMARK_BROADCAST_STREAM") or DEFAULT_BROADCAST_STREAM
    return mailer


def default_mailer(env: Mapping[str, str]) -> dict:
    if env.get("POSTMARK_SERVER_TOKEN"):
        return {"BACKEND": POSTMARK_BACKEND, "OPTIONS": postmark_options(env)}
    if env.get("EMAIL_HOST"):
        return {"BACKEND": SMTP_BACKEND, "OPTIONS": smtp_options(env)}
    return {"BACKEND": CONSOLE_BACKEND}


def postmark_options(env: Mapping[str, str]) -> dict:
    options = {"server_token": env["POSTMARK_SERVER_TOKEN"], "send_defaults": dict(NO_TRACKING)}
    if env.get("POSTMARK_MESSAGE_STREAM"):
        options["message_stream"] = env["POSTMARK_MESSAGE_STREAM"]
    return options


def smtp_options(env: Mapping[str, str]) -> dict:
    return {
        "host": env["EMAIL_HOST"], "port": int(env.get("EMAIL_PORT") or 587),
        "username": env.get("EMAIL_HOST_USER", ""), "password": env.get("EMAIL_HOST_PASSWORD", ""),
        "use_tls": env.get("EMAIL_USE_TLS", "true").lower() in TRUE_WORDS,
    }


def anymail_settings(env: Mapping[str, str]) -> dict:
    """The ANYMAIL setting: only the webhook secret, since the mailer holds the rest."""
    secret = webhook_secret(env)
    return {"WEBHOOK_SECRET": secret} if secret else {}


def webhook_secret(env: Mapping[str, str]) -> str | None:
    """The "user:password" Postmark will send with its webhooks (used from step 2 on)."""
    user, password = env.get("POSTMARK_WEBHOOK_USER"), env.get("POSTMARK_WEBHOOK_PASSWORD")
    return f"{user}:{password}" if user and password else None


def email_is_set_up() -> bool:
    """False while emails are only printed to the server log."""
    return settings.MAILERS["default"]["BACKEND"] != CONSOLE_BACKEND
