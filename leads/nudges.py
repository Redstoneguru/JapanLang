"""Nudges that invite free learners to book a trial, shown in the flashcard app.

Where: the end of a study session (a milestone if they just reached one), a bar on the
home page, and the progress page. The rules keep them rare:

- learners only, and none while their email has a trial booked;
- after a trial (unless repeat trials are on), only a quiet "ready for regular lessons?" link;
- one nudge a day: once the end-of-session, milestone or progress one has shown, nothing
  else that day, and the home bar hides too. The progress one may show again on reload;
- the home bar stays away for a week after it's closed;
- the home bar waits until the learner has studied a card and isn't on their sign-up day,
  so a new learner's first screen points at their cards. Their first invitation is the
  one at the end of a study session. The menu's "Free trial lesson" link is always there;
- if this week's trials are all taken, the nudge says which week has free ones.

Every link is tagged utm_source=app and utm_campaign=<kind>, so the funnel page shows
which nudge led to a booking. While the tutor views as a learner, nothing is recorded.
"""

from dataclasses import asdict, dataclass
from datetime import datetime, timedelta
from functools import cached_property
from urllib.parse import urlencode

from django.urls import reverse
from django.utils import timezone

from accounts.impersonation import Impersonation
from flashcards.models import Review
from flashcards.srs import study_date
from scheduling.emails import reply_to_addresses
from scheduling.models import BookingSettings

from . import milestones
from .models import NudgeState
from .trial_stage import BOOKED, HAD, next_open_week, trial_stage

SESSION_END, HOME, PROGRESS, AFTER_TRIAL = "session-end", "home", "progress", "after-trial"
HOME_BAR_WAITS = timedelta(days=1)  # after sign-up


@dataclass(frozen=True)
class Nudge:
    kind: str
    text: str
    cta: str
    url: str
    closable: bool = False  # the home bar has a ✕
    quiet: bool = False  # the after-trial link: no trial pitch

    def as_json(self) -> dict:
        return asdict(self)


def trial_link(kind: str) -> str:
    tags = {"utm_source": "app", "utm_medium": "nudge", "utm_campaign": kind, "from": "Flashcard app"}
    return f"{reverse('trial_book')}?{urlencode(tags)}"


def regular_lessons_link() -> str:
    """After a trial, regular lessons are arranged by email with the tutor."""
    to = reply_to_addresses()
    return f"mailto:{to[0]}?{urlencode({'subject': 'Regular lessons'})}" if to else ""


class Nudges:
    """Which nudge, if any, one learner sees at each place, right now."""

    def __init__(self, user, now: datetime | None = None, record: bool = True):
        self.user, self.now, self.record = user, now or timezone.now(), record

    @classmethod
    def for_request(cls, request) -> "Nudges":
        return cls(request.user, record=not Impersonation.is_active(request))

    # ---------- the three places ----------
    def at_session_end(self) -> Nudge | None:
        if not self._pitching:
            return None
        milestone = milestones.new_milestone(self.user, self.now, self.state.milestones)
        text = milestones.message(milestone) if milestone else self._cards_today_text()
        kind = f"milestone-{milestone}" if milestone else SESSION_END
        return self._offer(kind, text) if self._claim(kind, milestone=milestone) else None

    def on_home(self) -> Nudge | None:
        if self._after_trial:
            return self._regular_lessons()
        if not self._pitching or self._home_bar_waits or self._home_bar_used_up:
            return None
        return self._offer(HOME, "Want to say these words out loud? Try a short free lesson with a tutor.", closable=True)

    def on_progress(self, recall: float | None) -> Nudge | None:
        if not self._pitching or not self._claim(PROGRESS, repeatable=True):
            return None
        if recall is None:
            return self._offer(PROGRESS, "A tutor can get you speaking the words you're learning.")
        return self._offer(PROGRESS, f"You're remembering {round(recall * 100)}% of your cards. "
                                     "A tutor can get you speaking them.")

    def close_bar(self) -> None:
        if self.record:
            self.state.close_bar(self.now)

    # ---------- rules ----------
    @cached_property
    def stage(self) -> str:
        return trial_stage(self.user.email, self.now, self.user)

    @cached_property
    def config(self) -> BookingSettings:
        return BookingSettings.load()

    @cached_property
    def state(self) -> NudgeState:
        return NudgeState.for_user(self.user)

    @cached_property
    def today(self):
        return study_date(self.now, self.user.study_zone)

    @property
    def _pitching(self) -> bool:
        """A learner who could book a free trial now."""
        if not self.user.is_learner or self.stage == BOOKED:
            return False
        return self.stage != HAD or self.config.allow_repeat_trials

    @property
    def _after_trial(self) -> bool:
        return self.user.is_learner and self.stage == HAD and not self.config.allow_repeat_trials

    @property
    def _home_bar_waits(self) -> bool:
        """A new learner: signed up within a day, or hasn't studied a card yet."""
        new = self.now - self.user.date_joined < HOME_BAR_WAITS
        return new or not Review.objects.filter(student=self.user).exists()

    @property
    def _home_bar_used_up(self) -> bool:
        return self.state.shown_today(self.today) or self.state.bar_closed(self.now)

    def _claim(self, kind: str, milestone: str = "", repeatable: bool = False) -> bool:
        """Takes today's one nudge for this kind, if it's still free."""
        if not self.state.may_show(kind, self.today, repeatable):
            return False
        if self.record:
            self.state.record(kind, self.today, milestone)
        return True

    # ---------- wording ----------
    def _offer(self, kind: str, text: str, closable: bool = False) -> Nudge:
        cta = f"Book a free {self.config.trial_minutes}-minute trial"
        return Nudge(kind, f"{text}{self._full_week_note()}", cta, trial_link(kind), closable=closable)

    def _full_week_note(self) -> str:
        week = next_open_week(self.config, self.now)
        return f" This week's free trials are taken; the next ones are the week of {week:%a %-d %b}." if week else ""

    def _cards_today_text(self) -> str:
        n = self._cards_today()
        return f"{n} card{'' if n == 1 else 's'} today. Want to say them out loud with a tutor?"

    def _cards_today(self) -> int:
        recent = Review.objects.filter(student=self.user, reviewed_at__gte=self.now - timedelta(days=1))
        zone = self.user.study_zone
        return len({card for when, card in recent.values_list("reviewed_at", "card_id") if study_date(when, zone) == self.today})

    def _regular_lessons(self) -> Nudge | None:
        url = regular_lessons_link()
        return Nudge(AFTER_TRIAL, "Enjoyed your trial? Ready for regular lessons?", "Get in touch", url, quiet=True) if url else None
