from django.apps import AppConfig


class SchedulingConfig(AppConfig):
    name = "scheduling"
    verbose_name = "Lessons & booking"

    def ready(self):
        from . import signals  # noqa: F401  (connects the login receiver)
