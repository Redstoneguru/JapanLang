"""Make the `magnets` package and build.py importable from these tests."""

import sys
from pathlib import Path

LEAD_MAGNETS = Path(__file__).resolve().parent.parent
if str(LEAD_MAGNETS) not in sys.path:
    sys.path.insert(0, str(LEAD_MAGNETS))
