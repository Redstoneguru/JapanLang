"""Development email backend: prints each email as an email app would show it.

Django's console backend prints the raw message, where long lines are split with
a trailing "=" (quoted-printable). Copying a link from that output breaks it, so
this one prints the decoded text instead, with every link on one line.
"""

from django.core.mail.backends.console import EmailBackend as ConsoleBackend

HEADERS = ("From", "To", "Cc", "Reply-To", "Subject", "Date")


class ReadableConsoleBackend(ConsoleBackend):
    def write_message(self, message):
        self.stream.write(readable(message.message()))
        self.stream.write("\n" + "-" * 79 + "\n")


def tagged(message, tag: str):
    """Labels an email (e.g. "reminder") so Postmark's stats show each kind separately.

    Postmark allows one tag per email. Other backends ignore it. Returns the message;
    None passes through, for builders that sometimes have nothing to send.
    """
    if message is not None:
        message.tags = [tag]
    return message


def readable(msg) -> str:
    """Headers, attachment names and the decoded plain-text body of one email."""
    lines = [f"{name}: {msg[name]}" for name in HEADERS if msg[name]]
    files = [part.get_filename() for part in msg.walk() if part.get_filename()]
    if files:
        lines.append("Attached: " + ", ".join(files))
    return "\n".join(lines) + "\n\n" + "\n".join(_texts(msg))


def _texts(msg) -> list[str]:
    parts = [p for p in msg.walk() if p.get_content_type() == "text/plain" and not p.get_filename()]
    return [p.get_payload(decode=True).decode(p.get_content_charset() or "utf-8") for p in parts]
