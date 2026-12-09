"""Runtime configuration, driven by environment variables."""

from __future__ import annotations

import os
from pathlib import Path

SOURCE_DIR = Path(os.environ.get("SCORESHIFT_SOURCE", "/data/source"))
BUILD_DIR = Path(os.environ.get("SCORESHIFT_BUILD", "/work/build"))
TARGET_KEY = os.environ.get("SCORESHIFT_TARGET_KEY", "C")

# A4 portrait, in centimetres, is the default score page.
PAGE_WIDTH_CM = 21.0
PAGE_HEIGHT_CM = 29.7
SCORE_SCALE = 0.9
SCORE_STAFF_SIZE = 19

GROUP_LABELS = {1: "A", 2: "B"}

PILOT_GROUPS = (1, 2)
PILOT_PER_GROUP = 10
PILOT_MIN_BARS = 12
PILOT_MAX_BARS = 20
