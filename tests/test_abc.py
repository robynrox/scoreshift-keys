from __future__ import annotations

import os
import unittest
from pathlib import Path

from scoreshift.abc import range_summary, strip_for_score
from scoreshift.catalog import scan

SOURCE = Path(os.environ.get("SCORESHIFT_SOURCE", "/data/source"))


class ScorePreparationTests(unittest.TestCase):
    def test_strip_removes_text_and_adds_layout(self) -> None:
        text = "\n".join(
            [
                "X:1",
                "T: A Title",
                "C: A Composer",
                "M: 4/4",
                "L: 1/4",
                "K: G",
                "[V: S1] G A B c |",
                "w: some lyrics",
            ]
        )
        score = strip_for_score(text)
        self.assertNotIn("A Title", score)
        self.assertNotIn("A Composer", score)
        self.assertNotIn("some lyrics", score)
        self.assertIn("%%pagewidth 21.0cm", score)
        self.assertIn("%%pageheight 29.7cm", score)
        self.assertLess(score.index("K: G"), score.index("%%pagewidth"))


@unittest.skipUnless(SOURCE.is_dir(), f"source directory not available: {SOURCE}")
class RealPieceTests(unittest.TestCase):
    def test_range_summary(self) -> None:
        piece = next(p for p in scan(SOURCE) if p.id == "027")
        text = (SOURCE / piece.filename).read_text(encoding="latin-1")
        summary = range_summary(text)
        self.assertGreater(summary["count"], 0)
        self.assertLessEqual(summary["min"], summary["max"])


if __name__ == "__main__":
    unittest.main()
