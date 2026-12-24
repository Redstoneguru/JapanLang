from django.urls import path

from . import views, views_app, views_unsubscribe

urlpatterns = [
    path("free/confirm/<str:code>/", views.confirm, name="lead_confirm"),
    path("free/get/<uuid:token>/", views.thanks, name="guide_thanks"),
    path("free/get/<uuid:token>/pdf/", views.download, name="guide_download"),
    path("free/get/<uuid:token>/join/", views.join_newsletter, name="guide_join"),
    path("free/unsubscribe/<str:code>/", views_unsubscribe.unsubscribe_page, name="unsubscribe"),
    path("free/<slug:slug>/", views.guide_page, name="guide_page"),
    path("free/<slug:slug>/sent/", views.guide_sent, name="guide_sent"),
    path("free/<slug:slug>/next/", views.next_steps, name="guide_next"),
    path("nudges/close/", views_app.close_nudge_bar, name="close_nudge_bar"),
    path("funnel/", views_app.funnel_stats, name="funnel_stats"),
]
