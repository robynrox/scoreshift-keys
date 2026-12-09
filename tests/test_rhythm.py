from __future__ import annotations

import os
import unittest
from pathlib import Path

from scoreshift.rhythm import profile
from scoreshift.catalog import scan

SOURCE = Path(os.environ.get("SCORESHIFT_SOURCE", "/data/source"))


class RhythmProfileTests(unittest.TestCase):
    def test_crotchets(self) -> None:
        text = "X:1\nM:4/4\nL:1/4\nK:C\n[V:S1] C D E F |\n"
        result = profile(text)
        self.assertEqual(result.level, 1)
        self.assertEqual(result.shortest_note, 1.0)
        self.assertFalse(result.has_tuplets)

    def test_quavers(self) -> None:
        text = "X:1\nM:4/4\nL:1/4\nK:C\n[V:S1] C D E F/ G/ A/ B/ |\n"
        result = profile(text)
        self.assertEqual(result.level, 2)
        self.assertEqual(result.shortest_note, 0.5)

    def test_semiquavers(self) -> None:
        text = "X:1\nM:4/4\nL:1/4\nK:C\n[V:S1] C D E F/4 G/4 A/4 B/4 |\n"
        result = profile(text)
        self.assertEqual(result.level, 3)
        self.assertEqual(result.shortest_note, 0.25)

    def test_tuplets_override(self) -> None:
        text = "X:1\nM:4/4\nL:1/8\nK:C\n[V:S1] (3 C D E (3 F G A |\n"
        result = profile(text)
        self.assertTrue(result.has_tuplets)
        self.assertEqual(result.level, 4)


@unittest.skipUnless(SOURCE.is_dir(), f"source directory not available: {SOURCE}")
class RealRhythmTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.pieces = {piece.id: piece for piece in scan(SOURCE)}

    def test_known_levels(self) -> None:
        self.assertEqual(self.pieces["059"].rhythm_level, 1)
        self.assertEqual(self.pieces["031"].rhythm_level, 2)
        self.assertEqual(self.pieces["113"].rhythm_level, 3)
        self.assertEqual(self.pieces["144"].rhythm_level, 4)
        self.assertTrue(self.pieces["144"].has_tuplets)


if __name__ == "__main__":
    unittest.main()
