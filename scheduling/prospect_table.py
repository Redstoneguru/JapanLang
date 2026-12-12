"""The rows and filters for the Prospects page's table (drawn in the browser by Tabulator).

Every prospect belongs to one group. The page opens showing the groups that need the
tutor's attention; the others are a tick away.
"""

from datetime import datetime

from django.urls import reverse

from .models import Prospect
from .prospects import prospect_sections

# (key, label, shown when the page opens), in the order rows are listed
GROUPS = (
    ("to_decide", "Waiting for your decision", True),
    ("upcoming", "Upcoming trial", True),
    ("decided", "Already decided", False),
    ("cancelled", "Cancelled", False),
)
LABELS = {key: label for key, label, _ in GROUPS}


class ProspectTable:
    def __init__(self, now: datetime):
        self.sections = prospect_sections(now)

    def rows(self) -> list[dict]:
        return [row(p, key) for key, _, _ in GROUPS for p in self.sections[key]]

    def filters(self) -> list[dict]:
        return [{"key": key, "label": label, "count": len(self.sections[key]), "checked": shown}
                for key, label, shown in GROUPS]


def row(p: Prospect, group: str) -> dict:
    trial = p.next_trial or p.last_trial
    return {
        "name": p.name, "email": p.email, "url": reverse("prospect_detail", args=[p.pk]),
        "group": group, "group_label": LABELS[group], "trial": trial.isoformat() if trial else None,
        "level": p.get_level_display(), "status": p.get_status_display(), "is_new": p.status == Prospect.Status.NEW,
    }
