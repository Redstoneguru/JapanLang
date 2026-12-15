from django.urls import path

from .views import PostmarkProblemsWebhook

urlpatterns = [
    path("webhooks/postmark/", PostmarkProblemsWebhook.as_view(), name="postmark_webhook"),
]
