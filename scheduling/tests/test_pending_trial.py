"""The "confirm your email" page for a trial that isn't confirmed yet: it says plainly the
trial isn't booked, offers resend / change address / open the inbox, owns up when no email
went out, and tells the page once the trial is confirmed.

The clock is fixed at Monday 1 March 2027, 09:00 in Los Angeles; open hours are
Monday–Friday 16:00–20:00.
"""

from datetime import datetime, time, timedelta
from unittest.mock import patch
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

import pytest
from django.core.cache import cache

from deliverability.guard import UnaskedEmailGuard
from deliverability.models import EmailProblem
from scheduling.booking import BookingError, BookingService
from scheduling.confirmation_email import ConfirmationEmail
from scheduling.models import Lesson, WeeklyAvailability

pytestmark = pytest.mark.django_db
NOW = datetime(2027, 3, 1, 9, 0, tzinfo=ZoneInfo("America/Los_Angeles"))
TRIAL = {"start": "2027-03-02T16:00:00-08:00", "name": "Mia", "email": "mia@gmail.com",
         "time_zone": "America/Los_Angeles", "website": ""}
CONFIRM = "Please confirm your free trial lesson"


@pytest.fixture(autouse=True)
def fixed_clock(settings):
    settings.TIME_ZONE = "America/Los_Angeles"
    for weekday in range(5):
        WeeklyAvailability.objects.create(weekday=weekday, start_time=time(16), end_time=time(20))
    with patch("django.utils.timezone.now", return_value=NOW):
        yield


def book(client, **extra):
    return client.post("/book/", TRIAL | extra)


def page(client, lesson=None, query=""):
    lesson = lesson or Lesson.objects.get()
    return client.get(f"/book/{lesson.manage_token}/{query}").content.decode()


def confirm_path(message) -> str:
    return urlsplit(next(l for l in message.body.splitlines() if "/book/confirm/" in l).strip()).path


# ---------- the page ----------
def test_the_page_says_the_trial_is_not_booked_yet(client, mailoutbox):
    book(client)
    html = page(client)
    for text in ("<h1>Your trial isn't booked yet</h1>", "Click <b>Confirm my lesson</b>", "Held for you until",
                 "not confirmed yet", "Resend the email", "<title>Your trial isn"):
        assert text in html


def test_the_page_points_to_the_spam_folder_up_front(client, mailoutbox):
    book(client)
    html = page(client)
    assert html.index("Check your spam or junk folder") < html.index("Resend the email")


def test_no_spam_tip_when_no_email_went_out(client, mailoutbox):
    book(client)
    assert "spam or junk" not in page(client, query="?unsent=1")


def test_the_page_explains_the_link_keeps_working(client, mailoutbox):
    book(client)
    assert "keeps working for 2 days" in page(client)


def test_cancel_is_a_small_link_not_a_button_in_the_card(client, mailoutbox):
    book(client)
    html = page(client)
    assert html.count("Cancel this booking") == 1 and "Changed your mind?" in html


def test_a_gmail_address_gets_an_open_gmail_button(client, mailoutbox):
    book(client)
    assert "Open Gmail" in page(client)


def test_the_open_gmail_button_knows_the_phone_apps(client, mailoutbox):
    book(client)
    html = page(client)
    assert 'data-ios="googlegmail://"' in html and "package=com.google.android.gm" in html
    assert "js/open_inbox.js" in html


def test_other_addresses_get_no_inbox_button(client, mailoutbox):
    book(client, email="mia@example.com")
    html = page(client)
    assert "Open " not in html.split("pending-actions")[1].split("</div>")[0]
    assert "open_inbox.js" not in html


def test_after_the_hold_the_page_says_the_time_is_not_held(client, mailoutbox):
    book(client)
    with patch("django.utils.timezone.now", return_value=NOW + timedelta(hours=1)):
        html = page(client)
    assert "isn't held any more" in html and "Held for you until" not in html


# ---------- no email went out ----------
def test_a_first_email_over_the_address_limit_is_admitted_on_the_page(client, mailoutbox):
    for _ in range(5):
        UnaskedEmailGuard("mia@gmail.com").allows()  # e.g. earlier bookings that were cancelled
    assert book(client).url.endswith("?unsent=1") and mailoutbox == []


def test_a_blocked_email_is_admitted_on_the_page(client, mailoutbox):
    EmailProblem.objects.create(email="mia@gmail.com", kind=EmailProblem.Kind.BOUNCED, occurred_at=NOW)
    response = book(client)
    assert response.url.endswith("?unsent=1") and mailoutbox == []
    html = client.get(response.url).content.decode()
    assert "couldn't send the confirmation email" in html and "Try sending again" in html


def test_a_sent_email_lands_on_the_normal_page(client, mailoutbox):
    response = book(client)
    assert not response.url.endswith("?unsent=1") and [m.subject for m in mailoutbox] == [CONFIRM]


# ---------- resend ----------
def resend(client, follow=True):
    return client.post(f"/book/{Lesson.objects.get().manage_token}/resend/", follow=follow)


def minute_passes():
    cache.delete(ConfirmationEmail(Lesson.objects.get())._recent_key())


def test_resend_sends_the_email_again_and_says_so(client, mailoutbox):
    book(client)
    minute_passes()
    html = resend(client).content.decode()
    assert [m.subject for m in mailoutbox] == [CONFIRM, CONFIRM] and "sent it again to mia@gmail.com" in html


def test_resending_straight_away_asks_them_to_wait(client, mailoutbox):
    book(client)
    html = resend(client).content.decode()
    assert len(mailoutbox) == 1 and "less than a minute ago" in html and "couldn't send" not in html


def test_many_quick_resends_never_reach_the_daily_limit(client, mailoutbox):
    book(client)
    for _ in range(10):
        resend(client, follow=False)
    minute_passes()
    assert "sent it again" in resend(client).content.decode()


def test_after_todays_emails_resend_points_to_the_ones_already_sent(client, mailoutbox):
    book(client)
    for _ in range(5):
        minute_passes()
        response = resend(client, follow=False)
    assert not response.url.endswith("?unsent=1") and len(mailoutbox) == 5
    html = client.get(response.url).content.decode()
    assert "already emailed mia@gmail.com several times today" in html and "couldn't send" not in html


def test_resend_to_a_bounced_address_says_it_could_not_send(client, mailoutbox):
    book(client)
    EmailProblem.objects.create(email="mia@gmail.com", kind=EmailProblem.Kind.BOUNCED, occurred_at=NOW)
    minute_passes()
    assert resend(client, follow=False).url.endswith("?unsent=1")


def test_resend_does_nothing_once_confirmed(client, mailoutbox):
    book(client)
    lesson = Lesson.objects.get()
    client.post(confirm_path(mailoutbox[0]))
    count = len(mailoutbox)
    client.post(f"/book/{lesson.manage_token}/resend/")
    assert len(mailoutbox) == count


def test_resend_needs_a_post(client, mailoutbox):
    book(client)
    assert client.get(f"/book/{Lesson.objects.get().manage_token}/resend/").status_code == 405


# ---------- change email ----------
def test_changing_the_email_keeps_the_time_and_emails_the_new_address(client, mailoutbox):
    book(client, email="mia@gmial.com")
    old = Lesson.objects.get()
    response = client.post(f"/book/{old.manage_token}/email/", {"email": "mia@gmail.com"})
    lesson = Lesson.objects.get()
    assert lesson.start == old.start and lesson.is_pending and lesson.prospect.email == "mia@gmail.com"
    assert response.url == f"/book/{lesson.manage_token}/" and mailoutbox[-1].to == ["mia@gmail.com"]


def test_the_link_sent_to_the_wrong_address_stops_working(client, mailoutbox):
    book(client, email="mia@gmial.com")
    old = Lesson.objects.get()
    client.post(f"/book/{old.manage_token}/email/", {"email": "mia@gmail.com"})
    assert client.get(confirm_path(mailoutbox[0])).status_code == 404
    assert client.get(f"/book/{old.manage_token}/").status_code == 404


def test_the_new_address_can_confirm(client, mailoutbox):
    book(client, email="mia@gmial.com")
    client.post(f"/book/{Lesson.objects.get().manage_token}/email/", {"email": "mia@gmail.com"})
    client.post(confirm_path(mailoutbox[-1]))
    assert Lesson.objects.get().is_scheduled


def test_changing_the_email_holds_the_time_afresh(client, mailoutbox):
    book(client)
    later = NOW + timedelta(minutes=20)
    with patch("django.utils.timezone.now", return_value=later):
        client.post(f"/book/{Lesson.objects.get().manage_token}/email/", {"email": "mia2@gmail.com"})
    assert Lesson.objects.get().hold_until == later + timedelta(minutes=30)


def test_the_change_page_shows_the_current_address(client, mailoutbox):
    book(client)
    html = client.get(f"/book/{Lesson.objects.get().manage_token}/email/").content.decode()
    assert 'value="mia@gmail.com"' in html and "Change your email address" in html


def test_an_invalid_address_is_refused(client, mailoutbox):
    book(client)
    lesson = Lesson.objects.get()
    response = client.post(f"/book/{lesson.manage_token}/email/", {"email": "not-an-email"})
    assert response.status_code == 200 and Lesson.objects.get().manage_token == lesson.manage_token


def test_an_address_that_already_has_a_trial_is_refused(client, mailoutbox):
    book(client, email="first@gmail.com")
    book(client, email="second@gmail.com", start="2027-03-03T16:00:00-08:00")
    second = Lesson.objects.get(prospect__email="second@gmail.com")
    client.post(confirm_path(mailoutbox[0]))
    html = client.post(f"/book/{second.manage_token}/email/", {"email": "first@gmail.com"}).content.decode()
    assert "already have a free trial" not in html  # the page reveals nothing about the address (F30)
    assert mailoutbox[-1].subject == "About your free trial booking"
    assert "already have a free trial" in mailoutbox[-1].body


def test_a_confirmed_trial_cannot_change_its_email(client, mailoutbox):
    book(client)
    lesson = Lesson.objects.get()
    client.post(confirm_path(mailoutbox[0]))
    response = client.post(f"/book/{lesson.manage_token}/email/", {"email": "other@gmail.com"})
    assert response.url == f"/book/{lesson.manage_token}/" and Lesson.objects.get().prospect.email == "mia@gmail.com"


def test_the_service_refuses_a_confirmed_trial():
    lesson = BookingService(now=NOW).book_trial(NOW.replace(day=2, hour=16), {"name": "Mia", "email": "m@x.com"})
    BookingService(now=NOW).confirm_trial(lesson)
    with pytest.raises(BookingError):
        BookingService(now=NOW).change_trial_email(lesson, "n@x.com")


# ---------- status, for the page to notice confirmation ----------
def test_status_reports_pending_then_scheduled(client, mailoutbox):
    book(client)
    url = f"/book/{Lesson.objects.get().manage_token}/status/"
    assert client.get(url).json() == {"status": "pending"}
    client.post(confirm_path(mailoutbox[0]))
    assert client.get(url).json() == {"status": "scheduled"}


def test_the_page_polls_for_confirmation(client, mailoutbox):
    book(client)
    lesson = Lesson.objects.get()
    html = page(client)
    assert f'data-trial-status="/book/{lesson.manage_token}/status/"' in html and "trial_pending.js" in html


def test_the_booked_page_does_not_poll(client, mailoutbox):
    book(client)
    client.post(confirm_path(mailoutbox[0]))
    assert "data-trial-status" not in page(client)
