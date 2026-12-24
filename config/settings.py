"""
Django settings for the JapanLang tutoring site.

Everything that differs between your laptop and production is read from
environment variables (or a `.env` file in the project root), so the same
code runs in both places. See README.md for the full list.
"""

import os
from pathlib import Path

import dj_database_url

from config.csp import content_security_policy
from config.email_config import anymail_settings, mailers
from config.error_alerts import admins, logging_config

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_dotenv():
    """Tiny .env loader so we don't need an extra dependency."""
    env_file = BASE_DIR / ".env"
    if not env_file.exists():
        return
    for line in env_file.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_dotenv()


def env_bool(name, default=False):
    return os.environ.get(name, str(default)).lower() in {"1", "true", "yes", "on"}


# Off unless asked for: a server missing DJANGO_DEBUG runs as production (no tracebacks, no
# built-in secret key). Local development sets DJANGO_DEBUG=true in .env (.env.example has it).
DEBUG = env_bool("DJANGO_DEBUG", False)
SECRET_KEY = os.environ.get(
    "DJANGO_SECRET_KEY",
    "dev-only-insecure-key-change-me" if DEBUG else None,
)
if not SECRET_KEY:
    raise RuntimeError("Set DJANGO_SECRET_KEY in production.")

ALLOWED_HOSTS = [h.strip() for h in os.environ.get("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1").split(",") if h.strip()]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.environ.get("DJANGO_CSRF_TRUSTED_ORIGINS", "").split(",") if o.strip()]
# A friendly page when a form was opened before a login change (accounts/csrf.py).
CSRF_FAILURE_VIEW = "accounts.csrf.csrf_failure"

INSTALLED_APPS = [
    "daphne",  # ASGI server; must come before staticfiles so `runserver` supports WebSockets
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "channels",
    "accounts",
    "flashcards",
    "documents",
    "dashboard",
    "scheduling",
    "leads",
    "deliverability",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.csp.ContentSecurityPolicyMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "scheduling.middleware.TutorTimezoneMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.csp",  # csp_nonce, for inline <script> blocks
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "accounts.context_processors.impersonation",
                "accounts.context_processors.contact",
                "accounts.context_processors.confirm_banner",
                "leads.learner_trial.learner_nav",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

# SQLite for local development; set DATABASE_URL=postgres://... in production.
DATABASES = {
    "default": dj_database_url.config(
        default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}",
        conn_max_age=600,
    )
}

# Live document editing goes through Channels. In-memory works for one process
# (fine locally); set REDIS_URL in production so several workers can share rooms.
REDIS_URL = os.environ.get("REDIS_URL")
if REDIS_URL:
    CHANNEL_LAYERS = {
        "default": {
            "BACKEND": "channels_redis.core.RedisChannelLayer",
            "CONFIG": {"hosts": [REDIS_URL]},
        }
    }
else:
    CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}

# Shared cache (used to rate-limit public trial bookings). Redis when available,
# so both app copies share one count; otherwise per-process memory.
if REDIS_URL:
    CACHES = {"default": {"BACKEND": "django.core.cache.backends.redis.RedisCache", "LOCATION": REDIS_URL}}

AUTH_USER_MODEL = "accounts.User"
# Email or username at login. The plain backend stays listed: existing sessions, impersonation
# and the welcome link name it, and removing it would log everyone out.
AUTHENTICATION_BACKENDS = ["accounts.backends.EmailOrUsernameBackend", "django.contrib.auth.backends.ModelBackend"]
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "home"
LOGOUT_REDIRECT_URL = "login"

PASSWORD_RESET_TIMEOUT = 7 * 24 * 3600  # password reset links work for 7 days

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "accounts.password_rules.PersonalInfoValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = os.environ.get("DJANGO_TIME_ZONE", "UTC")
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": (
            "django.contrib.staticfiles.storage.StaticFilesStorage"
            if DEBUG
            else "whitenoise.storage.CompressedManifestStaticFilesStorage"
        )
    },
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework.authentication.SessionAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_RENDERER_CLASSES": (
        ["rest_framework.renderers.JSONRenderer", "rest_framework.renderers.BrowsableAPIRenderer"]
        if DEBUG
        else ["rest_framework.renderers.JSONRenderer"]
    ),
}

# Public address of the site, used for links in emails (e.g. https://japanlang.com).
SITE_URL = os.environ.get("SITE_URL", "http://localhost:8000")

# Email (lesson confirmations and reminders). Sent through Postmark when
# POSTMARK_SERVER_TOKEN is set, else through SMTP when EMAIL_HOST is set, else
# printed to the server log (decoded, so links can be clicked). A local server (DEBUG on)
# always prints to the log unless SEND_REAL_EMAIL=true. See config/email_config.py.
MAILERS = mailers(os.environ, local=DEBUG)
ANYMAIL = anymail_settings(os.environ)  # webhook secret for Postmark's bounce reports
DEFAULT_FROM_EMAIL = os.environ.get("DEFAULT_FROM_EMAIL", "JapanLang <lessons@localhost>")
# Most emails a day that strangers can make the site send (trial and guide confirmations,
# welcome emails, password resets), so a flood can't use up the Postmark allowance (deliverability/guard.py).
UNASKED_EMAIL_DAILY_CAP = int(os.environ.get("UNASKED_EMAIL_DAILY_CAP", "200"))
# Optional Cloudflare Turnstile bot check on the public forms (config/bot_check.py). Off when unset.
TURNSTILE_SITE_KEY = os.environ.get("TURNSTILE_SITE_KEY", "")
TURNSTILE_SECRET_KEY = os.environ.get("TURNSTILE_SECRET_KEY", "")
# Where replies to emails sent to students, prospects and learners go. Empty: the tutor's account email.
REPLY_TO_EMAIL = os.environ.get("REPLY_TO_EMAIL", "")

# Follow-up emails to people who got a free PDF and ticked the email box (leads/follow_up.py).
# Off until FOLLOW_UP_EMAILS_ON=true, and never sent without a POSTAL_ADDRESS for the footer
# (anti-spam law). They go from BROADCAST_FROM_EMAIL (e.g. "JapanLang <hello@news.japanlang.com>").
FOLLOW_UP_EMAILS_ON = os.environ.get("FOLLOW_UP_EMAILS_ON", "").lower() in {"1", "true", "yes", "on"}
POSTAL_ADDRESS = os.environ.get("POSTAL_ADDRESS", "")
BROADCAST_FROM_EMAIL = os.environ.get("BROADCAST_FROM_EMAIL", "") or DEFAULT_FROM_EMAIL

# Where lead-magnets/build.py puts the free PDF guides offered on the public pages.
LEAD_MAGNET_PDF_DIR = Path(os.environ.get("LEAD_MAGNET_PDF_DIR", BASE_DIR / "lead-magnets" / "pdf"))

# Starting daily new-card limit for new students (each student can change theirs in Settings).
FLASHCARDS_NEW_PER_DAY = int(os.environ.get("FLASHCARDS_NEW_PER_DAY", "10"))

# FSRS scheduler (flashcards/srs.py).
# Target chance of remembering a card when it comes due. Higher = more reviews.
FSRS_DESIRED_RETENTION = float(os.environ.get("FSRS_DESIRED_RETENTION", "0.9"))
# Optional: 21 comma-separated weights from the FSRS optimizer, trained on your
# students' review history. Empty = FSRS's published defaults.
FSRS_PARAMETERS = tuple(float(x) for x in os.environ.get("FSRS_PARAMETERS", "").split(",") if x.strip()) or None
FSRS_FUZZ = env_bool("FSRS_FUZZ", True)

if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_SSL_REDIRECT = env_bool("DJANGO_SECURE_SSL_REDIRECT", True)
    # Browsers remember to use HTTPS only. Hard to undo, so it starts at one hour and
    # leaves subdomains alone; raise DJANGO_HSTS_SECONDS (e.g. 31536000) once all is well.
    SECURE_HSTS_SECONDS = int(os.environ.get("DJANGO_HSTS_SECONDS", "3600"))
    # Subdomains (mail., news.) are email-only, and the preload list is a long-term promise: both stay off.
    SILENCED_SYSTEM_CHECKS = ["security.W005", "security.W021"]

# Content-Security-Policy on every page (config/csp.py).
SECURE_CSP = content_security_policy()

# Error alerts by email (config/error_alerts.py): to ERROR_EMAIL, else REPLY_TO_EMAIL.
ADMINS = admins(os.environ)
SERVER_EMAIL = DEFAULT_FROM_EMAIL
EMAIL_SUBJECT_PREFIX = "[JapanLang error] "
LOGGING = logging_config(alerts_on=bool(ADMINS) and not DEBUG)
