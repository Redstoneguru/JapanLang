"""The development email backend prints emails readably, with links unbroken."""

from io import StringIO

from django.core.mail import EmailMessage

from config.mail import ReadableConsoleBackend, tagged

LINK = "http://localhost:8000/book/confirm/" + "IjcxMDAzYmQyLTUyYTktNDg1MC1hYTIz" * 3 + "/"


def printed(message) -> str:
    out = StringIO()
    ReadableConsoleBackend(stream=out).send_messages([message])
    return out.getvalue()


def test_long_links_stay_on_one_line():
    text = printed(EmailMessage("Please confirm", f"Confirm here:\n{LINK}\n", "a@example.com", ["b@example.com"]))
    assert LINK in text and "=\n" not in text


def test_headers_and_non_ascii_text_are_shown_decoded():
    msg = EmailMessage("Trial booked", "Kai Müller · 15 minutes", "a@example.com", ["kai@example.com"],
                       reply_to=["tutor@example.com"])
    text = printed(msg)
    assert "To: kai@example.com" in text and "Reply-To: tutor@example.com" in text
    assert "Subject: Trial booked" in text and "Kai Müller · 15 minutes" in text


def test_attachments_are_named_not_dumped():
    msg = EmailMessage("Lesson booked", "See you then", "a@example.com", ["b@example.com"])
    msg.attach("lesson.ics", "BEGIN:VCALENDAR\nEND:VCALENDAR\n", "text/calendar")
    text = printed(msg)
    assert "Attached: lesson.ics" in text and "BEGIN:VCALENDAR" not in text


def test_tagged_sets_one_tag_and_returns_the_message():
    msg = EmailMessage("Reminder", "Soon", "a@example.com", ["b@example.com"])
    assert tagged(msg, "reminder") is msg and msg.tags == ["reminder"]


def test_tagged_passes_none_through():
    assert tagged(None, "reminder") is None


def test_console_backend_ignores_tags():
    msg = tagged(EmailMessage("Reminder", "Soon", "a@example.com", ["b@example.com"]), "reminder")
    assert "Subject: Reminder" in printed(msg)
