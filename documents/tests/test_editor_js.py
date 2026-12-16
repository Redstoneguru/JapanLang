"""Runs the shared-document editor's JavaScript tests (frontend/src/tests/) with Node, if it's installed."""

import shutil
import subprocess
from pathlib import Path

import pytest

JS_TESTS = Path(__file__).resolve().parents[2] / "frontend" / "src" / "tests"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node isn't installed")
def test_editor_js():
    files = [str(f) for f in sorted(JS_TESTS.glob("*.test.mjs"))]
    assert files, "no editor JS tests found"
    result = subprocess.run(["node", "--test", *files], capture_output=True, text=True, timeout=60)
    assert result.returncode == 0, result.stdout + result.stderr
