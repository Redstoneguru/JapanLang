from django.apps import AppConfig


class SchedulingConfig(AppConfig):
    name = "scheduling"
    verbose_name = "Lessons & booking"

    def ready(self):
        from config import site_url_check  # noqa: F401  (registers the SITE_URL system check)
        from . import signals  # noqa: F401  (connects the login receiver)
