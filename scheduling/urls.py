from django.urls import path

from . import api, views_first_lesson, views_pending, views_prospects, views_public, views_student, views_tutor

api_patterns = [
    path("schedule/slots/", api.slots, name="api_slots"),
    path("schedule/events/", api.tutor_events, name="api_tutor_events"),
    path("schedule/lessons/<int:pk>/move/", api.tutor_move, name="api_tutor_move"),
]

urlpatterns = [
    # Tutor
    path("calendar/", views_tutor.tutor_calendar, name="tutor_calendar"),
    path("calendar/feed/<uuid:token>.ics", views_tutor.feed, name="tutor_feed"),
    path("calendar/feed/reset/", views_tutor.feed_reset, name="tutor_feed_reset"),
    path("calendar/lessons/new/", views_tutor.lesson_new, name="tutor_lesson_new"),
    path("calendar/lessons/<int:pk>/", views_tutor.tutor_lesson, name="tutor_lesson"),
    path("calendar/lessons/<int:pk>/cancel/", views_tutor.tutor_cancel, name="tutor_cancel"),
    path("calendar/settings/", views_tutor.schedule_settings, name="schedule_settings"),
    path("calendar/emails/", views_prospects.email_previews, name="email_previews"),
    path("prospects/", views_prospects.prospect_list, name="prospect_list"),
    path("prospects/<int:pk>/", views_prospects.prospect_detail, name="prospect_detail"),
    path("prospects/<int:pk>/make-student/", views_prospects.prospect_make_student, name="prospect_make_student"),
    path("prospects/<int:pk>/signup-link/", views_prospects.prospect_send_signup_link, name="prospect_send_signup_link"),
    path("prospects/<int:pk>/delete/", views_prospects.prospect_delete, name="prospect_delete"),
    path("calendar/settings/hours/", views_tutor.hours_add, name="hours_add"),
    path("calendar/settings/time-off/", views_tutor.time_off_add, name="time_off_add"),
    path("calendar/settings/time-off/<int:pk>/cancel-lessons/", views_tutor.time_off_cancel_clashes,
         name="time_off_cancel_clashes"),
    path("calendar/settings/series/", views_tutor.series_add, name="series_add"),
    path("calendar/settings/series/<int:pk>/stop/", views_tutor.series_stop, name="series_stop"),
    path("calendar/settings/<slug:kind>/<int:pk>/delete/", views_tutor.delete_item, name="schedule_delete"),
    # Students
    path("lessons/", views_student.my_lessons, name="my_lessons"),
    path("lessons/book/", views_student.book_lesson, name="book_lesson"),
    path("lessons/<int:pk>/change/", views_student.change_lesson, name="change_lesson"),
    path("lessons/<int:pk>/cancel/", views_student.cancel_lesson, name="cancel_lesson"),
    # Prospects (no login)
    path("book/", views_public.trial_book, name="trial_book"),
    path("book/confirm/<str:code>/", views_public.trial_confirm, name="trial_confirm"),
    path("book/<uuid:token>/", views_public.trial_manage, name="trial_manage"),
    path("book/<uuid:token>/lesson.ics", views_public.trial_calendar_file, name="trial_calendar_file"),
    path("book/<uuid:token>/change/", views_public.trial_change, name="trial_change"),
    path("book/<uuid:token>/status/", views_pending.trial_status, name="trial_status"),
    path("book/<uuid:token>/resend/", views_pending.trial_resend, name="trial_resend"),
    path("book/<uuid:token>/email/", views_pending.trial_change_email, name="trial_change_email"),
    path("book/<uuid:token>/cancel/", views_public.trial_cancel, name="trial_cancel"),
    path("book/<uuid:token>/first-lesson/", views_first_lesson.first_lesson, name="first_lesson"),
]
