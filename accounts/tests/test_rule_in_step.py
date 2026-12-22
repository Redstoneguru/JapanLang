"""The free trial's "Got it N times in a row" rule must match the logged-in scheduler's
learning steps, in Python (accounts/trial_cards.py) and in the browser
(static/js/trial_rule.js), so a card the trial calls learned is learned after sign-up too."""

import re
from pathlib import Path

from django.conf import settings

from accounts.trial_cards import GOT_IT_IN_A_ROW
from flashcards.srs import LEARNING_STEPS

TRIAL_RULE_JS = Path(settings.BASE_DIR) / "static" / "js" / "trial_rule.js"


def js_got_it_in_a_row() -> int:
    match = re.search(r"const GOT_IT_IN_A_ROW = (\d+);", TRIAL_RULE_JS.read_text())
    assert match, "GOT_IT_IN_A_ROW not found in trial_rule.js"
    return int(match.group(1))


def test_python_rule_matches_learning_steps():
    assert GOT_IT_IN_A_ROW == len(LEARNING_STEPS)


def test_js_rule_matches_learning_steps():
    assert js_got_it_in_a_row() == len(LEARNING_STEPS)
