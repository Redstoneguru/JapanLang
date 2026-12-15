"""The page Postmark calls with bounces and spam complaints."""

from anymail.exceptions import AnymailWebhookValidationFailure
from anymail.webhooks.postmark import PostmarkTrackingWebhookView


class PostmarkProblemsWebhook(PostmarkTrackingWebhookView):
    """Anymail's Postmark tracking webhook, refusing every request until a username and password are set.

    Anymail on its own accepts anyone when ANYMAIL["WEBHOOK_SECRET"] is missing; this site never does.
    """

    warn_if_no_basic_auth = False

    def validate_request(self, request):
        if not self.basic_auth:
            raise AnymailWebhookValidationFailure("Set POSTMARK_WEBHOOK_USER and POSTMARK_WEBHOOK_PASSWORD first")
