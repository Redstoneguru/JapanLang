from django.urls import path

from . import views

urlpatterns = [
    path("free/confirm/<str:code>/", views.confirm, name="lead_confirm"),
    path("free/get/<uuid:token>/", views.thanks, name="guide_thanks"),
    path("free/get/<uuid:token>/pdf/", views.download, name="guide_download"),
    path("free/<slug:slug>/", views.guide_page, name="guide_page"),
    path("free/<slug:slug>/sent/", views.guide_sent, name="guide_sent"),
    path("free/<slug:slug>/next/", views.next_steps, name="guide_next"),
]
