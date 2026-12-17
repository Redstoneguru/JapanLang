from django.contrib import admin
from django.contrib.auth import views as auth_views
from django.urls import include, path
from django.views.generic import TemplateView
from rest_framework.routers import DefaultRouter

from accounts import views as accounts
from accounts.login_limits import LimitedAdminLoginForm, LimitedLoginForm
from accounts.logout import ForgetfulLogoutView
from accounts import views_confirmation as confirmation
from accounts.password_reset import TaggedPasswordResetForm
from accounts.verification import ConfirmingSetPasswordForm
from dashboard import views as dashboard
from deliverability import urls as deliverability_urls
from documents import views as documents
from flashcards import api as flashcards_api
from flashcards import views as flashcards
from leads import urls as leads_urls
from scheduling import urls as scheduling_urls

admin.site.login_form = LimitedAdminLoginForm  # wrong passwords are limited there too

router = DefaultRouter()
router.register("decks", flashcards_api.DeckViewSet, basename="deck")

api_patterns = [
    path("", include(router.urls)),
    path("study/", flashcards_api.start_study, name="api_study"),
    path("study/summary/", flashcards_api.study_summary, name="api_study_summary"),
    path("reviews/", flashcards_api.create_review, name="api_review"),
    path("cards/<int:pk>/note/", flashcards_api.card_note, name="api_card_note"),
    path("sessions/<int:pk>/end/", flashcards_api.end_session, name="api_session_end"),
    path("me/stats/", dashboard.stats_api, name="api_my_stats"),
    *scheduling_urls.api_patterns,
    path("students/<int:pk>/stats/", dashboard.stats_api, name="api_student_stats"),
]

urlpatterns = [
    path("", dashboard.home, name="home"),
    path("login/", auth_views.LoginView.as_view(template_name="accounts/login.html", authentication_form=LimitedLoginForm),
         name="login"),
    path("logout/", ForgetfulLogoutView.as_view(), name="logout"),
    path("privacy/", TemplateView.as_view(template_name="privacy.html"), name="privacy"),
    path("start/", accounts.start, name="start"),
    path("start/decks/", accounts.deck_picker, name="deck_picker"),
    path("start/study/", accounts.study_preview, name="study_preview"),
    path("start/study/more/", accounts.trial_more, name="trial_more"),
    path("start/account/", accounts.signup, name="signup"),
    path("confirm-email/<str:code>/", confirmation.confirm_email, name="confirm_email"),
    path("settings/resend-confirmation/", confirmation.resend_my_confirmation, name="resend_my_confirmation"),
    path("settings/close-confirm-banner/", confirmation.close_confirm_banner, name="close_confirm_banner"),
    path(
        "password/reset/",
        auth_views.PasswordResetView.as_view(
            template_name="accounts/password_reset.html", form_class=TaggedPasswordResetForm,
            success_url="/password/reset/sent/",
        ),
        name="password_reset",
    ),
    path(
        "password/reset/sent/",
        auth_views.PasswordResetDoneView.as_view(template_name="accounts/password_reset_sent.html"),
        name="password_reset_done",
    ),
    path(
        "password/reset/<uidb64>/<token>/",
        auth_views.PasswordResetConfirmView.as_view(
            template_name="accounts/password_reset_confirm.html", post_reset_login=True,
            post_reset_login_backend="django.contrib.auth.backends.ModelBackend", success_url="/",
            form_class=ConfirmingSetPasswordForm,
        ),
        name="password_reset_confirm",
    ),
    path(
        "password/",
        auth_views.PasswordChangeView.as_view(template_name="accounts/password_change.html", success_url="/"),
        name="password_change",
    ),
    # Flashcards
    path("decks/", flashcards.deck_list, name="deck_list"),
    path("decks/new/", flashcards.deck_new, name="deck_new"),
    path("decks/<int:pk>/", flashcards.deck_detail, name="deck_detail"),
    path("decks/<int:pk>/edit/", flashcards.deck_edit, name="deck_edit"),
    path("decks/<int:pk>/delete/", flashcards.deck_delete, name="deck_delete"),
    path("decks/<int:pk>/add/", flashcards.deck_add, name="deck_add"),
    path("decks/<int:pk>/remove/", flashcards.deck_remove, name="deck_remove"),
    path("decks/<int:pk>/practice/", flashcards.deck_practice, name="deck_practice"),
    path("study/", flashcards.study, name="study"),
    path("settings/", accounts.settings_view, name="settings"),
    path("settings/delete/", accounts.delete_account, name="delete_account"),
    # Documents
    path("docs/", documents.document_list, name="document_list"),
    path("docs/new/", documents.document_new, name="document_new"),
    path("docs/<int:pk>/", documents.document_detail, name="document_detail"),
    path("docs/<int:pk>/settings/", documents.document_settings, name="document_settings"),
    path("docs/<int:pk>/archive/", documents.document_archive, name="document_archive"),
    # Progress / tutor tools
    path("progress/", dashboard.my_progress, name="my_progress"),
    path("students/", accounts.student_list, name="student_list"),
    path("students/<int:pk>/", accounts.student_detail, name="student_detail"),
    path("students/<int:pk>/make-student/", accounts.make_learner_a_student, name="make_learner_a_student"),
    path("students/<int:pk>/delete/", accounts.tutor_delete_user, name="tutor_delete_user"),
    path("students/<int:pk>/resend-confirmation/", confirmation.resend_confirmation_for, name="resend_confirmation_for"),
    path("students/<int:pk>/impersonate/", accounts.impersonate_start, name="impersonate_start"),
    path("impersonate/stop/", accounts.impersonate_stop, name="impersonate_stop"),
    path("students/<int:pk>/reviews.csv", dashboard.export_reviews_csv, name="student_reviews_csv"),
    path("students/reviews.csv", dashboard.export_reviews_csv, name="all_reviews_csv"),
    # Free PDF guides (public)
    path("", include(leads_urls.urlpatterns)),
    # Lessons & booking
    path("", include(scheduling_urls.urlpatterns)),
    # API (Django REST Framework)
    path("api/", include(api_patterns)),
    # Postmark's bounce and spam-complaint reports
    path("", include(deliverability_urls.urlpatterns)),
    path("admin/", admin.site.urls),
]
