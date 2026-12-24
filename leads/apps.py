from django.apps import AppConfig


class LeadsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "leads"
    verbose_name = "Leads (free PDF sign-ups)"

    def ready(self):
        from . import receivers  # noqa: F401  (unsubscribes on Postmark's reports)
