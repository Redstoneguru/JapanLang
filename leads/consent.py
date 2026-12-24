"""The marketing tickbox's wording, shared by the free-guide and sign-up forms.

Research-backed (December 2026): name the benefit, keep it small, and say how to stop. It
names the trial offers too, since the follow-up emails (leads/follow_up.py) make them. Bold benefit, muted way out: templates/_marketing_consent.html.
"""

BENEFIT = "Email me short Japanese tips and free-trial offers."  # what leads/follow_up.py sends
WAY_OUT = "Unsubscribe anytime."
LABEL = f"{BENEFIT} {WAY_OUT}"
