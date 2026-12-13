"""One email preview: a title, when it's sent, and the messages it would send."""

from dataclasses import dataclass, field

from django.core.mail import EmailMessage


@dataclass
class Preview:
    title: str
    when: str
    messages: list[EmailMessage] = field(default_factory=list)
