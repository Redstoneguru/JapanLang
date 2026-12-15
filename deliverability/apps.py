from django.apps import AppConfig


class DeliverabilityConfig(AppConfig):
    """Bounces and spam complaints that Postmark reports back to the site."""

    default_auto_field = "django.db.models.BigAutoField"
    name = "deliverability"

    def ready(self):
        from . import receivers  # noqa: F401  (connects to Anymail's tracking signal)
