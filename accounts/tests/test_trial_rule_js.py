"""Runs the browser-side JavaScript tests (accounts/tests/js/: the trial rule and the booking
picker's week helpers) with Node, if it's installed."""

import shutil
import subprocess
from pathlib import Path

import pytest

JS_TESTS = Path(__file__).parent / "js"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node isn't installed")
def test_trial_rule_js():
    files = [str(f) for f in sorted(JS_TESTS.glob("*.test.js"))]
    result = subprocess.run(["node", "--test", *files], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
