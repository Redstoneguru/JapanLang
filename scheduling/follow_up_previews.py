"""Previews of the follow-up emails after a free guide (leads/follow_up.py), for the
email previews page. Built from an unsaved, made-up lead with the same code that sends
the real ones: every guide's version of day 1, and both versions of day 5."""

from leads.follow_up import STEPS, Step
from leads.follow_up_email import FollowUpEmail, Learner
from leads.follow_up_run import switched_on
from leads.guides import GUIDES
from leads.models import Lead

from .preview import Preview

WHEN = {
    1: "1 day after they say yes to tips. Each guide has its own tip and subject line: all four are shown.",
    3: "Day 3. Your story, and asks them to reply with why they're learning.",
    5: "Day 5. The free flashcards; someone who already has an account gets their progress instead. Both are shown.",
    7: "Day 7. Rick's quote, then the trial button.",
    10: "Day 10. The four usual reasons people hold back, with your prices, then the trial button.",
    14: "Day 14, the last one. Nothing is sent after it.",
}
STOP_RULES = (" They stop for good once someone books or has had a trial, becomes a student, unsubscribes, "
              "or their address bounces.")
LEARNER = Learner(has_account=True, cards_studied=40)


def sample_lead(guide: str = GUIDES[1].slug) -> Lead:
    return Lead(email="mia@example.com", guide=guide, utm_source="instagram", utm_campaign="sfx-1")


def status() -> str:
    if switched_on():
        return " Switched on."
    return " Switched off: nothing is sent until FOLLOW_UP_EMAILS_ON and POSTAL_ADDRESS are set."


def messages(step: Step) -> list:
    if step.day == 1:
        return [FollowUpEmail(sample_lead(g.slug), step).message() for g in GUIDES]
    learners = [Learner(), LEARNER] if step.day == 5 else [Learner()]
    return [FollowUpEmail(sample_lead(), step, learner).message() for learner in learners]


def follow_up_previews() -> list[Preview]:
    first = STEPS[0]
    previews = [Preview(f"Day {s.day}", WHEN[s.day], messages(s)) for s in STEPS]
    previews[0].when = WHEN[first.day] + STOP_RULES + status()
    return previews
