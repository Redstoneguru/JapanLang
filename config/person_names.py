"""Names typed into the public forms (sign-up, free guides, trial booking).

The name goes into the first line of an email the site sends to whatever address was typed,
so a stranger could otherwise use the forms to send our branded email carrying their own
link ("Hi WIN-PRIZES.example,"). Names can't hold links, web addresses or email addresses.
"""

import re

from django.core.exceptions import ValidationError

WEB_ADDRESS = re.compile(r"://|www\.|@|[\w-]\.[a-z]{2,}", re.IGNORECASE)
NOT_A_NAME = "Please enter just your name, without links or email addresses."


def no_web_addresses(value: str) -> None:
    """Validator for name fields: refuses anything that looks like a link or an address."""
    if WEB_ADDRESS.search(value or ""):
        raise ValidationError(NOT_A_NAME, code="not_a_name")
